# -*- coding: utf-8 -*-
"""
微信公众号文章列表获取模块
通过抓包工具（Reqable/Fiddler）获取token，然后调用接口获取文章列表
"""

import json
import logging
import random
import time
from typing import List, Optional, Tuple
from urllib import parse

from .core.fetchers import CurlCffiFetcher, FetchRequest

logger = logging.getLogger(__name__)


class ArticleListFetcher:
    """微信公众号文章列表获取器"""

    def __init__(self, headers: Optional[dict] = None):
        """
        初始化文章列表获取器

        Args:
            headers: 请求头，如果为None则使用默认请求头
        """
        self.fetcher = CurlCffiFetcher()
        self.headers = headers or {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
        }
        self.biz = None
        self.uin = None
        self.key = None
        self.pass_ticket = None

    def parse_token_from_url(self, token_url: str) -> bool:
        """
        从Reqable/Fiddler抓包的URL中解析token参数

        Args:
            token_url: 抓包工具复制的完整URL，例如：
                https://mp.weixin.qq.com/mp/profile_ext?action=home&__biz=xxx&uin=xxx&key=xxx&pass_ticket=xxx

        Returns:
            bool: 解析成功返回True，失败返回False
        """
        try:
            # 解析URL，提取query参数（parse_qs会自动解码URL编码的参数）
            parsed_url = parse.urlparse(token_url)
            query_dict = parse.parse_qs(parsed_url.query)

            # 提取关键参数（parse_qs返回列表，取第一个值）
            self.biz = query_dict.get("__biz", [None])[0]
            self.uin = query_dict.get("uin", [None])[0]
            self.key = query_dict.get("key", [None])[0]
            self.pass_ticket = query_dict.get("pass_ticket", [None])[0]

            # 验证参数是否齐全
            if self.biz and self.uin and self.pass_ticket and self.key:
                logger.info(f"Token参数解析成功: __biz={self.biz[:10]}..., uin={self.uin[:10]}...")
                return True
            else:
                missing = []
                if not self.biz: missing.append("__biz")
                if not self.uin: missing.append("uin")
                if not self.key: missing.append("key")
                if not self.pass_ticket: missing.append("pass_ticket")
                logger.error(f"Token参数不完整，缺少: {', '.join(missing)}")
                return False
        except Exception as e:
            logger.error(f"解析token URL失败: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            return False

    def get_article_list_page(self, page: int) -> Optional[List[dict]]:
        """
        获取指定页的文章列表

        Args:
            page: 页码（从0开始，第0页对应第一页数据）

        Returns:
            List[dict]: 文章列表，每个文章包含 title, url, publish_time 等信息
                       如果获取失败返回None
        """
        if not all([self.biz, self.uin, self.key, self.pass_ticket]):
            logger.error("Token参数不完整，请先调用 parse_token_from_url()")
            return None

        # 构建请求URL（每页10篇文章，offset = page * 10）
        offset = page * 10
        url = (
            f"https://mp.weixin.qq.com/mp/profile_ext?action=getmsg&__biz={self.biz}"
            f"&f=json&offset={offset}&count=10&is_ok=1&scene=124"
            f"&uin={self.uin}&key={self.key}&pass_ticket={self.pass_ticket}"
            f"&wxtoken=&appmsg_token=&x5=0&f=json"
        )

        try:
            # 构建请求
            request = FetchRequest(
                url=url,
                headers=self.headers,
                timeout=15.0,
                method="GET",
            )

            # 发送请求
            logger.info(f"正在获取第 {page + 1} 页文章列表...")
            response_text = self.fetcher.fetch(request)
            
            # 检查响应（完全按照Access_wechat_article的逻辑顺序：先检查是否有数据，再检查错误）
            # 注意：响应中可能同时包含"home_page_list"字符串（在其他位置），但关键是检查app_msg_ext_info
            if 'app_msg_ext_info' in response_text:
                # 有数据，继续解析（完全按照Access_wechat_article的逻辑）
                try:
                    # 解析JSON数据（和Access_wechat_article一样：先解析外层JSON，再解析general_msg_list）
                    response_json = json.loads(response_text)
                    
                    # general_msg_list是一个嵌套的JSON字符串，需要二次解析
                    general_msg_list_str = response_json.get("general_msg_list", "")
                    if not general_msg_list_str:
                        logger.warning(f"第 {page + 1} 页响应中没有general_msg_list字段")
                        return None
                    
                    general_msg_list = json.loads(general_msg_list_str)
                    article_list_data = general_msg_list.get("list", [])
                    
                    if not article_list_data:
                        logger.warning(f"第 {page + 1} 页文章列表为空")
                        return []
                        
                except (json.JSONDecodeError, KeyError) as e:
                    logger.error(f"解析文章列表JSON失败: {str(e)}")
                    logger.error(f"响应内容（前500字符）: {response_text[:500]}")
                    return None

                # 提取文章信息（在if分支内执行，确保article_list_data已定义）
                articles = []
                for item in article_list_data:
                    try:
                        comm_info = item.get("comm_msg_info", {})
                        app_msg_info = item.get("app_msg_ext_info", {})

                        # 时间戳转换
                        timestamp = comm_info.get("datetime", 0)
                        publish_time = time.strftime("%Y-%m-%d", time.localtime(timestamp))

                        # 主文章信息
                        title = app_msg_info.get("title", "")
                        content_url = app_msg_info.get("content_url", "")
                        cover = app_msg_info.get("cover", "")

                        # 处理URL（移除 #wechat_redirect 和 amp;）
                        if content_url:
                            content_url = content_url.replace("#wechat_redirect", "")
                            content_url = content_url.replace("amp;", "")

                        if title and content_url:
                            articles.append({
                                "title": title,
                                "url": content_url,
                                "publish_time": publish_time,
                                "cover": cover,
                            })

                        # 处理多图文（一篇文章包含多个子文章）
                        multi_items = app_msg_info.get("multi_app_msg_item_list", [])
                        for multi_item in multi_items:
                            multi_title = multi_item.get("title", "")
                            multi_url = multi_item.get("content_url", "")
                            multi_cover = multi_item.get("cover", "")

                            if multi_url:
                                multi_url = multi_url.replace("#wechat_redirect", "")
                                multi_url = multi_url.replace("amp;", "")

                            if multi_title and multi_url:
                                articles.append({
                                    "title": multi_title,
                                    "url": multi_url,
                                    "publish_time": publish_time,  # 使用同一发布时间
                                    "cover": multi_cover,
                                })

                    except Exception as e:
                        logger.warning(f"解析文章项失败: {str(e)}")
                        continue

                logger.info(f"第 {page + 1} 页包含 {len(articles)} 篇文章")
                return articles
            elif '"home_page_list":[]' in response_text:
                # 注意：这个检查必须是精确的 "home_page_list":[]，表示操作频繁
                logger.warning("操作频繁，请稍后再试。可能是账号被封禁。")
                logger.warning(f"完整响应: {response_text[:500]}")
                return None
            else:
                # 可能是最后一页或请求失败
                logger.warning(f"第 {page + 1} 页没有更多文章，响应: {response_text[:200]}")
                return None

        except Exception as e:
            logger.error(f"获取第 {page + 1} 页文章列表失败: {str(e)}")
            return None

    def get_all_articles(
        self, max_pages: Optional[int] = None, delay_range: Tuple[float, float] = (3.0, 7.0)
    ) -> List[dict]:
        """
        获取公众号的所有文章列表

        Args:
            max_pages: 最大页数，如果为None则获取全部文章
            delay_range: 每页之间的延迟时间范围（秒），用于避免被封禁

        Returns:
            List[dict]: 所有文章的列表
        """
        if not all([self.biz, self.uin, self.key, self.pass_ticket]):
            logger.error("Token参数不完整，请先调用 parse_token_from_url()")
            return []

        all_articles = []
        page = 0

        logger.info("开始获取公众号所有文章列表...")

        while True:
            # 检查是否超过最大页数
            if max_pages is not None and page >= max_pages:
                logger.info(f"已达到最大页数限制（{max_pages}页）")
                break

            # 获取当前页文章
            articles = self.get_article_list_page(page)
            
            if articles is None or len(articles) == 0:
                logger.info("没有更多文章，获取完成")
                break

            all_articles.extend(articles)

            # 如果本页文章数少于10篇，说明已经是最后一页
            if len(articles) < 10:
                logger.info("已获取最后一页，获取完成")
                break

            # 延迟，避免请求过快被封禁
            if delay_range:
                delay = random.uniform(delay_range[0], delay_range[1])
                logger.info(f"等待 {delay:.2f} 秒后继续...")
                time.sleep(delay)

            page += 1

        logger.info(f"共获取到 {len(all_articles)} 篇文章")
        return all_articles

    def get_articles_by_page_range(
        self, page_start: int, page_end: int, delay_range: Tuple[float, float] = (3.0, 7.0)
    ) -> List[dict]:
        """
        获取指定页数范围的文章列表

        Args:
            page_start: 起始页（从1开始）
            page_end: 结束页（从1开始，包含）
            delay_range: 每页之间的延迟时间范围（秒）

        Returns:
            List[dict]: 文章列表
        """
        if not all([self.biz, self.uin, self.key, self.pass_ticket]):
            logger.error("Token参数不完整，请先调用 parse_token_from_url()")
            return []

        if page_start > page_end:
            logger.warning("起始页大于结束页，已自动交换")
            page_start, page_end = page_end, page_start

        all_articles = []
        logger.info(f"获取第 {page_start} 至 {page_end} 页的文章列表")

        for page in range(page_start - 1, page_end):  # 转换为从0开始的索引
            articles = self.get_article_list_page(page)
            
            if articles is None or len(articles) == 0:
                logger.warning(f"第 {page + 1} 页获取失败或为空，跳过")
                continue

            all_articles.extend(articles)

            # 延迟
            if delay_range and page < page_end - 1:  # 最后一页不需要延迟
                delay = random.uniform(delay_range[0], delay_range[1])
                logger.info(f"等待 {delay:.2f} 秒后继续...")
                time.sleep(delay)

        logger.info(f"共获取到 {len(all_articles)} 篇文章")
        return all_articles

    def get_public_account_home_url(self, article_url: str) -> Optional[str]:
        """
        根据文章URL获取公众号主页URL（用于在微信中打开）
        
        参考Access_wechat_article的实现方式，从HTML中提取var appuin的值作为biz参数

        Args:
            article_url: 公众号的任意一篇文章URL

        Returns:
            str: 公众号主页URL，如果获取失败返回None
        """
        try:
            from .crawler import WeChatNewsCrawler

            # 使用爬虫获取文章内容，从中提取公众号信息
            crawler = WeChatNewsCrawler(article_url, save_path="temp/")
            html = crawler.fetch_content()

            # 从HTML中提取biz参数
            # 参考Access_wechat_article的实现：提取var appuin的值
            import re
            appuin_match = re.search(r"var appuin = (.*?);", html)
            if appuin_match:
                appuin_value = appuin_match.group(1)
                # 从appuin值中提取引号内的内容（可能是单引号或双引号）
                quoted_values = re.findall(r'["\']([^"\']*)["\']', appuin_value)
                biz = None
                for value in quoted_values:
                    if value:
                        biz = value
                        break
                
                if biz:
                    # 公众号主页链接
                    home_url = f"https://mp.weixin.qq.com/mp/profile_ext?action=home&__biz={biz}&scene=124#wechat_redirect"
                    logger.info("成功获取公众号主页URL")
                    return home_url
                else:
                    logger.error("无法从var appuin中提取biz值")
                    return None
            else:
                logger.error("无法在HTML中找到var appuin变量")
                return None

        except Exception as e:
            logger.error(f"获取公众号主页URL失败: {str(e)}")
            return None

    def get_article_details(
        self, article_url: str, article_title: str, article_html: str
    ) -> Optional[dict]:
        """
        获取文章详情（阅读量、点赞数、转发数、在看数等）
        
        注意：此功能需要token，请先调用 parse_token_from_url()

        Args:
            article_url: 文章URL
            article_title: 文章标题
            article_html: 文章HTML内容（用于提取comment_id和req_id）

        Returns:
            dict: 包含阅读量、点赞数等信息的字典，如果获取失败返回None
                格式: {
                    "read_num": 阅读量,
                    "like_num": 点赞数,
                    "share_num": 转发数,
                    "show_read": 在看数,
                    "comments": 评论列表,
                    "comment_likes": 评论点赞数列表
                }
        """
        if not all([self.biz, self.uin, self.key, self.pass_ticket]):
            logger.error("Token参数不完整，请先调用 parse_token_from_url()")
            return None

        try:
            # 获取详细信息前延时，防止请求过快被封禁（参考Access_wechat_article的延时机制）
            import random
            delay_time = random.uniform(3.0, 7.0)  # 随机延时3-7秒
            time.sleep(delay_time)
            logger.debug(f"获取详细信息前延时 {delay_time:.2f} 秒")
            import re
            import random

            # 从HTML中提取必要参数
            # 提取comment_id
            comment_id_match = re.search(r"var comment_id = '(.*?)'.*", article_html)
            comment_id = comment_id_match.group(1) if comment_id_match else ""

            # 提取req_id
            if "var req_id = " in article_html:
                req_id = article_html.split("var req_id = ")[1].split(";")[0].replace("'", "").replace('"', "")
            else:
                req_id = ""

            # 从URL中提取mid, sn, idx
            mid = article_url.split("mid=")[1].split("&")[0] if "mid=" in article_url else ""
            sn = article_url.split("sn=")[1].split("&")[0] if "sn=" in article_url else ""
            idx = article_url.split("idx=")[1].split("&")[0] if "idx=" in article_url else ""

            # 生成随机数r
            r = "0." + "".join([str(random.randint(0, 9)) for _ in range(16)])

            # 构建请求URL和数据
            detail_url = (
                f"https://mp.weixin.qq.com/mp/getappmsgext?f=json&mock=&fasttmplajax=1&f=json"
                f"&uin={self.uin}&key={self.key}&pass_ticket={self.pass_ticket}&__biz={self.biz}"
            )

            data = {
                "r": r,
                "sn": sn,
                "mid": mid,
                "idx": idx,
                "req_id": req_id,
                "title": article_title,
                "comment_id": comment_id,
                "appmsg_type": "9",
                "__biz": self.biz,
                "pass_ticket": self.pass_ticket,
                "abtest_cookie": "",
                "devicetype": "Windows 10 x64",
                "version": "63090b13",
                "is_need_ticket": "0",
                "is_need_ad": "0",
                "is_need_reward": "0",
                "both_ad": "0",
                "reward_uin_count": "0",
                "send_time": "",
                "msg_daily_idx": "1",
                "is_original": "0",
                "is_only_read": "1",
                "scene": "38",
                "is_temp_url": "0",
                "item_show_type": "0",
                "tmp_version": "1",
                "more_read_type": "0",
                "appmsg_like_type": "2",
                "related_video_sn": "",
                "related_video_num": "5",
                "vid": "",
                "is_pay_subscribe": "0",
                "pay_subscribe_uin_count": "0",
                "has_red_packet_cover": "0",
                "album_id": "1296223588617486300",
                "album_video_num": "5",
                "cur_album_id": "undefined",
                "is_public_related_video": "NaN",
                "encode_info_by_base64": "undefined",
                "exptype": "",
                "export_key_extinfo": "",
                "business_type": "0",
            }

            # 发送POST请求获取文章详情
            request = FetchRequest(
                url=detail_url,
                headers=self.headers,
                timeout=15.0,
                method="POST",
                data=data,
            )

            response_text = self.fetcher.fetch(request)
            response_json = json.loads(response_text)

            # 检查API响应是否包含错误
            base_resp = response_json.get("base_resp", {})
            if base_resp:
                ret = base_resp.get("ret", 0)
                if ret != 0:
                    err_msg = base_resp.get("err_msg", "未知错误")
                    logger.warning(f"API返回错误: ret={ret}, err_msg={err_msg}")
                    logger.debug(f"完整响应: {response_text[:500]}")
                    return None

            # 检查是否有appmsgstat字段（关键数据字段）
            if "appmsgstat" not in response_json:
                logger.warning(f"API响应中缺少appmsgstat字段，可能获取失败")
                logger.debug(f"响应内容: {response_text[:500]}")
                return None

            # 提取数据（使用jsonpath或直接访问）
            try:
                import jsonpath

                read_num = jsonpath.jsonpath(response_json, "$..read_num")
                like_num = jsonpath.jsonpath(response_json, "$..old_like_num")
                share_num = jsonpath.jsonpath(response_json, "$..share_num")
                show_read = jsonpath.jsonpath(response_json, "$..show_read")

                read_num = read_num[0] if read_num and read_num[0] is not None else 0
                like_num = like_num[0] if like_num and like_num[0] is not None else 0
                share_num = share_num[0] if share_num and share_num[0] is not None else 0
                show_read = show_read[0] if show_read and show_read[0] is not None else 0
            except (ImportError, Exception):
                # 如果没有jsonpath，尝试直接访问
                appmsgstat = response_json.get("appmsgstat", {})
                if not appmsgstat:
                    logger.warning(f"API响应中appmsgstat为空，可能获取失败")
                    logger.debug(f"响应内容: {response_text[:500]}")
                    return None
                    
                read_num = appmsgstat.get("read_num", 0)
                like_num = appmsgstat.get("old_like_num", 0)
                share_num = appmsgstat.get("share_num", 0)
                show_read = appmsgstat.get("show_read", 0)
                
                # 如果所有数据都是0或None，且没有其他信息，可能是获取失败
                # 但这不能作为判断标准，因为有些文章确实可能是0
                # 所以我们只检查是否有appmsgstat字段存在

            # 获取评论（可选）
            comments = []
            comment_likes = []
            if comment_id:
                try:
                    comment_url = (
                        f"https://mp.weixin.qq.com/mp/appmsg_comment?action=getcomment&__biz={self.biz}"
                        f"&appmsgid={mid}&idx={idx}&comment_id={comment_id}&offset=0&limit=100"
                        f"&uin={self.uin}&key={self.key}&pass_ticket={self.pass_ticket}"
                        f"&wxtoken=&devicetype=Windows+10&clientversion=62060833&appmsg_token="
                    )

                    comment_request = FetchRequest(
                        url=comment_url,
                        headers=self.headers,
                        timeout=15.0,
                        method="GET",
                    )

                    comment_response = self.fetcher.fetch(comment_request)
                    comment_json = json.loads(comment_response)

                    try:
                        import jsonpath

                        comments = jsonpath.jsonpath(comment_json, "$..content") or []
                        comment_likes = jsonpath.jsonpath(comment_json, "$..like_num") or []
                    except (ImportError, Exception):
                        # 如果没有jsonpath，尝试直接访问
                        comment_list = comment_json.get("comment", {}).get("comment_list", [])
                        comments = [c.get("content", "") for c in comment_list]
                        comment_likes = [c.get("like_num", 0) for c in comment_list]
                except Exception as e:
                    logger.warning(f"获取评论失败: {str(e)}")

            logger.info(f"文章详情获取成功: {article_title} - 阅读量:{read_num}, 点赞数:{like_num}")

            return {
                "read_num": read_num,
                "like_num": like_num,
                "share_num": share_num,
                "show_read": show_read,
                "comments": comments,
                "comment_likes": comment_likes,
            }

        except Exception as e:
            logger.error(f"获取文章详情失败: {str(e)}")
            return None
