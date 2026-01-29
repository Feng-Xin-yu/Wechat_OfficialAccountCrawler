# -*- coding: utf-8 -*-
"""
批量爬取模块
结合文章列表获取器和单篇文章爬虫，实现批量爬取功能
"""

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import List, Optional

from .article_list_fetcher import ArticleListFetcher
from .crawler import WeChatNewsCrawler
from .storage import ArticleStorage, FailedUrlStorage
from .details_storage import ArticleDetailsStorage

logger = logging.getLogger(__name__)


def normalize_wechat_url(url: str) -> str:
    """
    规范化微信公众号文章URL
    
    只做 http:// 转换为 https://，保留完整URL格式
    不简化URL，因为完整URL格式（/s?mid=xxx&idx=...&sn=xxx）可以直接访问
    
    Args:
        url: 原始URL，可能是以下格式之一：
            - http://mp.weixin.qq.com/s?__biz=...&mid=xxx&idx=...&sn=xxx&...
            - https://mp.weixin.qq.com/s/xxx
            - http://mp.weixin.qq.com/s/xxx
            
    Returns:
        str: 规范化后的URL（仅协议转换为https，保留原有格式）
    """
    if not url:
        return url
    
    # 将 http:// 转换为 https://，保留完整URL格式
    url = url.replace("http://mp.weixin.qq.com", "https://mp.weixin.qq.com")
    
    # 处理amp;转义（URL中的&amp;应转换为&）
    # 但要注意不要影响已经在URL中的正常&符号
    url = url.replace("amp;", "")
    
    # 移除尾部的 #wechat_redirect（如果存在）
    url = url.replace("#wechat_redirect", "")
    
    return url


class BatchCrawler:
    """批量爬取器"""

    def __init__(self, save_path: str = "data/", save_format: str = "json", lists_path: str = None, 
                 enable_details: bool = False):
        """
        初始化批量爬取器

        Args:
            save_path: 文章保存路径
            save_format: 保存格式，可选 "json" 或 "csv"，默认为 "json"
            lists_path: 列表文件保存路径（失败URL等），如果为None则从save_path推断
            enable_details: 是否获取文章详细信息（阅读量、点赞数等），默认为False
        """
        self.save_path = save_path
        self.save_format = save_format
        self.enable_details = enable_details
        self.article_fetcher = ArticleListFetcher()
        
        # 初始化存储管理器
        self.article_storage = ArticleStorage(save_path, save_format)
        
        # 确定lists_path
        if lists_path is None:
            save_path_obj = Path(save_path)
            if save_path_obj.name == "articles":
                lists_path = str(save_path_obj.parent / "lists")
            else:
                lists_path = str(Path(save_path) / "lists")
        
        self.failed_url_storage = FailedUrlStorage(lists_path)
        
        # 如果启用详细信息，初始化详细信息存储管理器
        # 详细信息应该和文章内容存储在同一目录（articles），而不是lists
        if enable_details:
            self.details_storage = ArticleDetailsStorage(save_path, save_format)
        else:
            self.details_storage = None
    
    def set_token(self, token_url: str) -> bool:
        """
        设置token（用于获取文章详细信息）
        
        Args:
            token_url: 从Reqable抓包复制的完整URL
            
        Returns:
            bool: 设置成功返回True，失败返回False
        """
        return self.article_fetcher.parse_token_from_url(token_url)

    def crawl_by_token(
        self,
        token_url: str,
        max_pages: Optional[int] = None,
        page_range: Optional[tuple] = None,
        delay_between_articles: float = 1.0,
    ) -> List[dict]:
        """
        通过抓包token批量爬取公众号文章

        Args:
            token_url: 从Reqable抓包复制的完整URL
            max_pages: 最大页数（如果设置page_range则忽略此参数）
            page_range: 页数范围，例如 (2, 5) 表示爬取第2-5页
            delay_between_articles: 每篇文章之间的延迟（秒）

        Returns:
            List[dict]: 爬取结果列表，包含成功和失败的信息
        """
        # 解析token
        if not self.article_fetcher.parse_token_from_url(token_url):
            logger.error("Token解析失败，请检查URL是否正确")
            return []

        # 获取文章列表
        if page_range:
            articles = self.article_fetcher.get_articles_by_page_range(
                page_range[0], page_range[1]
            )
        else:
            articles = self.article_fetcher.get_all_articles(max_pages=max_pages)

        if not articles:
            logger.warning("未获取到文章列表")
            return []

        # 批量爬取文章内容
        return self._crawl_articles(articles, delay_between_articles)

    def crawl_by_url_list(
        self, urls: List[str], delay_between_articles: float = 1.0
    ) -> List[dict]:
        """
        通过URL列表批量爬取文章

        Args:
            urls: 文章URL列表
            delay_between_articles: 每篇文章之间的延迟（秒）

        Returns:
            List[dict]: 爬取结果列表
        """
        articles = [{"title": "", "url": url, "publish_time": ""} for url in urls]
        return self._crawl_articles(articles, delay_between_articles)
    
    def crawl_by_article_list(
        self, articles: List[dict], delay_between_articles: float = 1.0
    ) -> List[dict]:
        """
        通过文章信息列表批量爬取文章（保留标题等信息）

        Args:
            articles: 文章信息列表，每个字典包含 url, title, publish_time 等字段
            delay_between_articles: 每篇文章之间的延迟（秒）

        Returns:
            List[dict]: 爬取结果列表
        """
        return self._crawl_articles(articles, delay_between_articles)

    def _check_article_exists(self, article_id: str) -> bool:
        """
        检查文章是否已存在于统一文件中
        
        Args:
            article_id: 文章ID
            
        Returns:
            bool: 文章是否存在
        """
        try:
            if self.save_format == "json":
                # JSON格式：检查JSON数组是否包含该文章
                if not self.article_storage.file_path.exists():
                    return False
                
                with open(self.article_storage.file_path, "r", encoding="utf-8") as f:
                    articles = json.load(f)
                
                # 检查是否有文章的news_id匹配
                return any(article.get("news_id") == article_id for article in articles)
            else:
                # CSV格式：检查CSV文件中是否包含该文章ID
                if not self.article_storage.file_path.exists():
                    return False
                
                import csv
                with open(self.article_storage.file_path, "r", encoding="utf-8-sig", newline="") as f:
                    reader = csv.DictReader(f)
                    return any(row.get("文章ID") == article_id for row in reader)
        except Exception:
            # 如果读取失败，返回False（认为不存在，允许重新爬取）
            return False
    
    def _check_file_exists(self, article_id: str) -> bool:
        """
        检查文章文件是否已存在（用于断点续传）
        
        Args:
            article_id: 文章ID
            
        Returns:
            bool: 文件是否存在
        """
        if self.save_format == "json":
            file_path = Path(self.save_path) / f"{article_id}.json"
        else:
            file_path = Path(self.save_path) / f"{article_id}.csv"
        
        return file_path.exists()
    
    def _get_article_id_from_url(self, url: str) -> str:
        """
        从URL中提取文章ID（用于检查文件是否存在）
        支持两种格式：
        1. /s/文章ID 格式（简化URL）
        2. /s?sn=xxx&... 格式（完整URL，使用sn参数作为ID）
        
        Args:
            url: 文章URL
            
        Returns:
            str: 文章ID，如果无法提取返回空字符串
        """
        try:
            # 处理 /s/文章ID 格式（简化URL）
            if "/s/" in url and "/s?" not in url:
                return url.split("/s/")[1].split("?")[0]
            
            # 处理 /s?sn=xxx&... 格式（完整URL）
            # 使用sn参数作为文章ID（sn是文章的唯一标识符）
            sn_match = re.search(r'[?&]sn=([a-zA-Z0-9]+)', url)
            if sn_match:
                return sn_match.group(1)
            
            # 如果都没有，尝试提取mid+idx作为ID（作为备选）
            mid_match = re.search(r'[?&]mid=(\d+)', url)
            if mid_match:
                idx_match = re.search(r'[?&]idx=(\d+)', url)
                if idx_match:
                    return f"{mid_match.group(1)}_idx{idx_match.group(1)}"
                return mid_match.group(1)
            
            # 如果以上都不行，尝试从/s/路径提取
            if "/s/" in url:
                return url.split("/s/")[1].split("?")[0].split("&")[0]
                
        except Exception:
            pass
        
        return ""
    
    def _detect_forwarded_article(self, html_content: str) -> bool:
        """
        检测是否为转发文章（转发其他公众号的文章）
        
        Args:
            html_content: HTML内容
            
        Returns:
            bool: 是否为转发文章
        """
        if not html_content:
            return False
        
        # 转发文章的常见特征：
        # 1. 包含跳转链接（如"点击跳转到原文"、"跳转到原公众号"等）
        # 2. 包含特定的跳转标记
        # 3. 包含iframe或跳转脚本
        
        forwarded_keywords = [
            "点击跳转到原文",
            "跳转到原公众号",
            "跳转到原文",
            "查看原文",
            "点击查看原文",
            "跳转查看原文",
            "iframe.*mp.weixin.qq.com",
            "location.href.*mp.weixin.qq.com",
            "window.location.*mp.weixin.qq.com",
            "redirect.*mp.weixin.qq.com",
        ]
        
        import re
        for keyword in forwarded_keywords:
            if re.search(keyword, html_content, re.IGNORECASE):
                return True
        
        return False
    
    def _save_failed_urls(self, failed_results: List[dict], save_path: str, lists_path: str = None):
        """
        保存失败的URL到文件
        
        Args:
            failed_results: 失败的结果列表
            save_path: 文章保存路径（用于兼容旧代码）
            lists_path: 列表文件保存路径（如果提供，则保存到此路径，否则使用save_path的父目录）
        """
        if not failed_results:
            return
        
        # 确定保存路径：优先使用lists_path，否则使用save_path的父目录下的lists目录
        if lists_path:
            failed_dir = Path(lists_path)
        else:
            # 如果save_path是articles目录，则使用父目录的lists目录
            save_path_obj = Path(save_path)
            if save_path_obj.name == "articles":
                failed_dir = save_path_obj.parent / "lists"
            else:
                failed_dir = save_path_obj / "lists"
        
        failed_dir.mkdir(parents=True, exist_ok=True)
        failed_file = failed_dir / "failed_urls.json"
        
        # 按错误类型分类
        forwarded_articles = [item for item in failed_results if item.get("error_type") == "forwarded"]
        other_failed = [item for item in failed_results if item.get("error_type") != "forwarded"]
        
        failed_data = {
            "total_failed": len(failed_results),
            "forwarded_count": len(forwarded_articles),
            "other_failed_count": len(other_failed),
            "save_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "forwarded_articles": forwarded_articles,
            "other_failed_articles": other_failed,
            "all_failed_articles": failed_results  # 保留完整列表以便兼容
        }
        
        with open(failed_file, "w", encoding="utf-8") as f:
            json.dump(failed_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"失败URL已保存到: {failed_file}")

    def _crawl_articles(
        self, articles: List[dict], delay: float, skip_existing: bool = True
    ) -> List[dict]:
        """
        内部方法：批量爬取文章内容

        Args:
            articles: 文章信息列表
            delay: 延迟时间
            skip_existing: 是否跳过已存在的文件（断点续传），默认为True

        Returns:
            List[dict]: 爬取结果
        """
        results = []
        failed_results = []
        total = len(articles)
        skipped_count = 0

        logger.info(f"开始批量爬取 {total} 篇文章...")
        if skip_existing:
            logger.info("已启用断点续传功能，将跳过已爬取的文章")

        for idx, article in enumerate(articles, 1):
            url = article["url"]
            title = article.get("title", "未知标题") or "未知标题"

            # 规范化URL（http转https，确保格式正确）
            normalized_url = normalize_wechat_url(url)
            if normalized_url != url:
                logger.debug(f"URL已规范化: {url} -> {normalized_url}")
                url = normalized_url

            # 断点续传：检查文章是否已存在于统一文件中（只对JSON格式检查）
            article_id = self._get_article_id_from_url(url)
            if skip_existing and article_id and self._check_article_exists(article_id):
                skipped_count += 1
                logger.info(f"[{idx}/{total}] ⏭ 跳过（已存在）: {title} (ID: {article_id})")
                results.append({
                    "status": "skipped",
                    "url": url,
                    "title": title,
                    "article_id": article_id,
                })
                continue

            try:
                print(f"\n[{idx}/{total}] 正在爬取: {title}")
                logger.info(f"[{idx}/{total}] 正在爬取: {title}")

                # 创建爬虫并运行（使用规范化后的URL，不单独保存文件）
                crawler = WeChatNewsCrawler(url, save_path=self.save_path)
                
                # 如果需要在获取详细信息，先获取HTML（避免在run()中重复请求）
                html_content = None
                if self.enable_details and self.details_storage:
                    html_content = crawler.fetch_content()
                
                result = crawler.run(persist=False, save_format=self.save_format)
                
                # 追加文章到统一文件
                self.article_storage.append_article(result.to_dict())

                # 如果需要获取详细信息（阅读量、点赞数等）
                details_info = None
                if self.enable_details and self.details_storage and html_content:
                    try:
                        details_info = self.article_fetcher.get_article_details(
                            url, result.title, html_content
                        )
                        
                        if details_info:
                            # 保存详细信息到单独文件
                            self.details_storage.append_details(
                                result.news_id,
                                result.title,
                                url,
                                result.meta_info.publish_time or article.get("publish_time", ""),
                                details_info
                            )
                            print(f"    - 阅读量: {details_info.get('read_num', 0)}, 点赞数: {details_info.get('like_num', 0)}")
                        else:
                            # 如果返回None，说明获取失败（可能是token过期或请求被限制）
                            logger.warning(f"获取文章详细信息失败，返回None（可能是token过期或请求被限制）")
                            print(f"    ⚠ 无法获取详细信息（可能是token过期，需要重新获取token）")
                    except Exception as e:
                        logger.warning(f"获取文章详细信息失败: {str(e)}")
                        print(f"    ⚠ 获取详细信息时发生异常: {str(e)}")

                # 显示爬取成功信息
                text_count = len(result.texts)
                image_count = len(result.images)
                video_count = len(result.videos)
                print(f"  ✓ 成功: {result.title}")
                print(f"    - 文本段落: {text_count} 段")
                print(f"    - 图片数量: {image_count} 张")
                print(f"    - 视频数量: {video_count} 个")
                if result.meta_info.author_name:
                    print(f"    - 作者: {result.meta_info.author_name}")
                if result.meta_info.publish_time:
                    print(f"    - 发布时间: {result.meta_info.publish_time}")

                results.append({
                    "status": "success",
                    "url": url,
                    "title": result.title,
                    "article_id": result.news_id,
                    "text_count": text_count,
                    "image_count": image_count,
                    "video_count": video_count,
                    "author": result.meta_info.author_name or "",
                    "publish_time": result.meta_info.publish_time or "",
                })

                logger.info(f"✓ 成功: {result.title} - 文本:{text_count}, 图片:{image_count}, 视频:{video_count}")

            except Exception as e:
                error_msg = str(e)
                
                # 尝试检测是否为转发文章
                error_type = None
                try:
                    # 尝试获取HTML内容来检测转发文章
                    crawler_temp = WeChatNewsCrawler(url, save_path=self.save_path)
                    html_content = crawler_temp.fetch_content()
                    if self._detect_forwarded_article(html_content):
                        error_type = "forwarded"
                        error_msg = "转发文章（需要跳转到原公众号）"
                except:
                    # 如果无法获取HTML，则无法判断，使用原始错误信息
                    pass
                
                print(f"  ✗ 失败: {error_msg}")
                if error_type == "forwarded":
                    print(f"    (检测到转发文章)")
                logger.error(f"✗ 失败: {title} - {error_msg}")
                
                failed_info = {
                    "url": url,
                    "title": title,
                    "article_id": article_id,
                    "error": error_msg,
                    "error_type": error_type or "unknown",
                }
                
                results.append({
                    "status": "failed",
                    **failed_info
                })
                
                failed_results.append(failed_info)
                
                # 实时保存失败的URL
                self.failed_url_storage.append_failed(failed_info)

            # 延迟（最后一篇不需要延迟）
            if idx < total and delay > 0:
                time.sleep(delay)

        # 失败URL已实时保存，这里不再需要一次性保存

        # 统计结果
        success_count = sum(1 for r in results if r["status"] == "success")
        failed_count = len(failed_results)
        
        print(f"\n" + "=" * 60)
        print(f"爬取完成统计:")
        print(f"  ✓ 成功: {success_count} 篇")
        if skipped_count > 0:
            print(f"  ⏭ 跳过（已存在）: {skipped_count} 篇")
        print(f"  ✗ 失败: {failed_count} 篇")
        print(f"  总计: {total} 篇")
        print("=" * 60)
        
        if failed_count > 0:
            print(f"\n⚠ 有 {failed_count} 篇文章爬取失败，失败URL已实时保存到:")
            print(f"   {self.failed_url_storage.get_file_path()}")
            print("   您可以稍后检查失败原因或手动重新爬取这些文章")
        
        logger.info(f"\n爬取完成！成功: {success_count}/{total}, 跳过: {skipped_count}/{total}, 失败: {failed_count}/{total}")

        return results
