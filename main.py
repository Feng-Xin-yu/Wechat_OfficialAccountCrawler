# -*- coding: utf-8 -*-
"""
微信公众号文章爬虫 - 主入口程序
运行此文件即可使用所有功能

参考 Access_wechat_article 的流程设计：
- 功能1：爬取单篇文章
- 功能2：获取公众号已发布的文章列表（需要token，保存列表）
- 功能3：批量下载公众号文章内容（从功能2保存的列表读取并批量爬取）
- 功能4：获取已爬取文章的详细信息（阅读量、点赞数等，需要token）
"""

import os
import json
from pathlib import Path
from official_account_crawler import WeChatNewsCrawler, BatchCrawler, ArticleListFetcher
from official_account_crawler.details_storage import ArticleDetailsStorage
import logging

logger = logging.getLogger(__name__)


# 数据存储目录
DATA_PATH = "data"
LISTS_PATH = os.path.join(DATA_PATH, "lists")  # 列表文件目录（文章列表、失败URL等）
ARTICLES_PATH = os.path.join(DATA_PATH, "articles")  # 文章内容目录
ARTICLE_LIST_FILE = os.path.join(LISTS_PATH, "article_list.json")
FAILED_URLS_FILE = os.path.join(LISTS_PATH, "failed_urls.json")


def ensure_data_dir():
    """确保数据目录存在"""
    Path(DATA_PATH).mkdir(parents=True, exist_ok=True)
    Path(LISTS_PATH).mkdir(parents=True, exist_ok=True)
    Path(ARTICLES_PATH).mkdir(parents=True, exist_ok=True)


def crawl_single_article():
    """功能1: 爬取单篇文章"""
    print("\n" + "=" * 60)
    print("功能1: 爬取单篇文章")
    print("=" * 60)
    
    url = input("\n请输入微信公众号文章链接（按回车使用默认链接）: ").strip()
    if not url:
        url = "https://mp.weixin.qq.com/s/3Sr6nYjE1RF05siTblD2mw"
        print(f"使用默认链接: {url}")
    
    print("\n请选择保存格式：")
    print("1. JSON格式（默认）")
    print("2. CSV格式")
    format_choice = input("请输入数字（1或2，默认1）: ").strip() or "1"
    save_format = "csv" if format_choice == "2" else "json"
    
    try:
        print(f"\n正在爬取文章...（保存格式: {save_format}）")
        crawler = WeChatNewsCrawler(url, save_path=DATA_PATH + "/")
        result = crawler.run(save_format=save_format)
        
        print("\n" + "=" * 60)
        print("✓ 爬取成功！")
        print("=" * 60)
        print(f"标题: {result.title}")
        print(f"作者: {result.meta_info.author_name}")
        print(f"发布时间: {result.meta_info.publish_time}")
        print(f"文本段落数: {len(result.texts)}")
        print(f"图片数量: {len(result.images)}")
        print(f"视频数量: {len(result.videos)}")
        if save_format == "json":
            print(f"\n保存路径: {crawler.get_save_json_path()}")
        else:
            print(f"\n保存路径: {crawler.get_save_csv_path()}")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n✗ 爬取失败: {str(e)}")
        print("请检查文章链接是否正确，或网络连接是否正常")


def get_article_list():
    """功能2: 获取公众号已发布的文章列表（整合了主页URL获取和文章列表获取）"""
    print("\n" + "=" * 60)
    print("功能2: 获取公众号已发布的文章列表")
    print("=" * 60)
    
    # 第一步：获取公众号主页URL
    print("\n【第一步】获取公众号主页URL")
    article_url = input("请输入公众号的任意一篇文章链接（按回车使用默认）: ").strip()
    if not article_url:
        article_url = "https://mp.weixin.qq.com/s/3Sr6nYjE1RF05siTblD2mw"
        print(f"使用默认链接: {article_url}")
    
    try:
        fetcher = ArticleListFetcher()
        home_url = fetcher.get_public_account_home_url(article_url)
        
        if not home_url:
            print("\n✗ 获取公众号主页URL失败，请检查文章链接是否正确")
            return
        
        print("\n" + "=" * 60)
        print("✓ 成功获取公众号主页URL")
        print("=" * 60)
        print(f"\n{home_url}")
        print("\n" + "=" * 60)
        print("接下来请按照以下步骤操作：")
        print("1. 打开Reqable抓包工具，开始抓包")
        print("2. 复制上面的链接")
        print("3. 在微信PC端打开，发送到'文件传输助手'")
        print("4. 点击链接打开公众号主页")
        print("5. 在Reqable中找到请求URL（包含 __biz, uin, key, pass_ticket 参数）")
        print("6. 复制完整URL，然后按回车继续")
        print("=" * 60)
        
        # 第二步：获取Token并获取文章列表
        print("\n【第二步】通过Token获取文章列表")
        print("（需要在Reqable中找到包含 __biz, uin, key, pass_ticket 参数的URL）")
        token_url = input("\n请输入从Reqable中复制的Token URL: ").strip()
        if not token_url:
            print("✗ Token URL不能为空")
            return
    
        print("\n【第三步】选择获取的页数")
        print("例如: 获取前3页的文章列表, 请输入 3")
        print("      公众号下全部文章列表, 请输入: 0 (注意: 全部列表可能需要较长时间)")
        print("      公众号下第2页到第5页的文章列表, 请输入 2-5")
        pages_input = input("请输入需要获取的页数(默认: 1): ").strip() or "1"
    
        # 解析token
        if not fetcher.parse_token_from_url(token_url):
            print("✗ Token URL解析失败，请检查URL格式是否正确")
            return
        
        # 解析页数
        if pages_input == "0":
            # 获取全部文章
            pages_start, pages_end = 0, 1
            max_pages = None
        elif "-" in pages_input:
            parts = pages_input.split("-")
            if len(parts) != 2:
                print("✗ 格式错误，请输入如 2-5 的格式")
                return
            pages_start = int(parts[0])
            pages_end = int(parts[1])
            max_pages = None
        else:
            pages_start = int(pages_input)
            pages_end = 1
            max_pages = pages_start
        
        # 获取文章列表
        print("\n开始获取文章列表...")
        if pages_input == "0":
            articles = fetcher.get_all_articles()
        elif max_pages:
            articles = []
            for page in range(max_pages):
                page_articles = fetcher.get_article_list_page(page)
                if page_articles:
                    articles.extend(page_articles)
                else:
                    break
        else:
            articles = fetcher.get_articles_by_page_range(pages_start, pages_end)
        
        if not articles:
            print("\n✗ 未获取到文章列表，请检查Token是否已过期或请求是否被限制")
            return
        
        # 保存文章列表
        ensure_data_dir()
        article_list_data = {
            "count": len(articles),
            "articles": articles
        }
        with open(ARTICLE_LIST_FILE, "w", encoding="utf-8") as f:
            json.dump(article_list_data, f, ensure_ascii=False, indent=2)
        
        print("\n" + "=" * 60)
        print("✓ 文章列表获取成功！")
        print("=" * 60)
        print(f"共获取到 {len(articles)} 篇文章")
        print(f"文章列表已保存到: {ARTICLE_LIST_FILE}")
        print(f"（列表文件保存在: {LISTS_PATH}/ 目录）")
        print("\n前5篇文章预览：")
        for i, article in enumerate(articles[:5], 1):
            print(f"  {i}. {article.get('title', '无标题')} ({article.get('publish_time', '')})")
        if len(articles) > 5:
            print(f"  ... 还有 {len(articles) - 5} 篇文章")
        print("\n提示: 现在可以使用功能3批量下载这些文章的内容")
        print("=" * 60)
        
    except ValueError as e:
        print(f"\n✗ 输入格式错误: {str(e)}")
    except Exception as e:
        print(f"\n✗ 获取文章列表失败: {str(e)}")
        import traceback
        traceback.print_exc()


def batch_download_articles():
    """功能3: 批量下载公众号文章内容（从功能2保存的列表读取并批量爬取）"""
    print("\n" + "=" * 60)
    print("功能3: 批量下载公众号文章内容")
    print("=" * 60)
    
    # 检查文章列表是否存在
    if not os.path.exists(ARTICLE_LIST_FILE):
        print("\n✗ 未找到文章列表文件！")
        print(f"请先使用功能2获取文章列表（文件应保存在: {ARTICLE_LIST_FILE}）")
        return
    
    # 读取文章列表
    try:
        with open(ARTICLE_LIST_FILE, "r", encoding="utf-8") as f:
            article_list_data = json.load(f)
        articles = article_list_data.get("articles", [])
        if not articles:
            print("\n✗ 文章列表为空！")
            return
    except Exception as e:
        print(f"\n✗ 读取文章列表失败: {str(e)}")
        return
    
    print(f"\n已找到 {len(articles)} 篇文章")
    
    print("\n请选择保存格式：")
    print("1. JSON格式（默认）")
    print("2. CSV格式")
    format_choice = input("请输入数字（1或2，默认1）: ").strip() or "1"
    save_format = "csv" if format_choice == "2" else "json"
    
    # 过滤有效的文章（必须有URL）
    valid_articles = [article for article in articles if article.get("url")]
    if not valid_articles:
        print("\n✗ 文章列表中没有有效的URL")
        return
    
    print(f"\n开始批量爬取 {len(valid_articles)} 篇文章...")
    print("（程序会自动跳过已爬取的文章，支持断点续传）")
    print(f"（文章内容将保存到: {ARTICLES_PATH}/ 目录）")
    print("（程序已自动添加延时，避免请求过快被封禁）")
    print("（这将需要一些时间，请耐心等待...）")
    
    try:
        batch_crawler = BatchCrawler(
            save_path=ARTICLES_PATH + "/", 
            save_format=save_format,
            lists_path=LISTS_PATH,
            enable_details=False  # 功能3不再获取详细信息
        )
        
        results = batch_crawler.crawl_by_article_list(valid_articles, delay_between_articles=1.5)
        
        # 统计结果
        success_count = sum(1 for r in results if r.get("status") == "success")
        skipped_count = sum(1 for r in results if r.get("status") == "skipped")
        failed_count = sum(1 for r in results if r.get("status") == "failed")
        
        print(f"\n数据已保存到 {ARTICLES_PATH}/ 目录（格式: {save_format}）")
        
        # 显示失败的URL（如果有）
        if failed_count > 0:
            print(f"\n失败URL详情已保存到: {FAILED_URLS_FILE}")
            failed_items = [r for r in results if r.get("status") == "failed"]
            
            # 分类显示：转发文章和其他失败
            forwarded_items = [item for item in failed_items if item.get("error_type") == "forwarded"]
            other_failed_items = [item for item in failed_items if item.get("error_type") != "forwarded"]
            
            if forwarded_items:
                print(f"\n⚠ 检测到 {len(forwarded_items)} 篇转发文章（需要跳转到原公众号）：")
                for i, item in enumerate(forwarded_items[:5], 1):  # 最多显示前5个
                    print(f"  {i}. {item.get('title', '未知标题')}")
                    print(f"     URL: {item.get('url', '')}")
                if len(forwarded_items) > 5:
                    print(f"  ... 还有 {len(forwarded_items) - 5} 篇转发文章，请查看 {FAILED_URLS_FILE} 了解详情")
            
            if other_failed_items:
                print(f"\n其他失败文章（{len(other_failed_items)} 篇）：")
                for i, item in enumerate(other_failed_items[:5], 1):  # 最多显示前5个
                    print(f"  {i}. {item.get('title', '未知标题')}")
                    print(f"     URL: {item.get('url', '')}")
                    print(f"     错误: {item.get('error', '未知错误')[:100]}")
                if len(other_failed_items) > 5:
                    print(f"  ... 还有 {len(other_failed_items) - 5} 个失败的文章，请查看 {FAILED_URLS_FILE} 了解详情")
        
        print("\n提示: 如果需要获取这些文章的详细信息（阅读量、点赞数等），可以使用功能4")
        
    except Exception as e:
        print(f"\n✗ 批量爬取失败: {str(e)}")
        import traceback
        traceback.print_exc()


def fetch_article_details():
    """功能4: 单独获取已爬取文章的详细信息（阅读量、点赞数等）"""
    print("\n" + "=" * 60)
    print("功能4: 获取已爬取文章的详细信息")
    print("=" * 60)
    
    # 检查文章文件是否存在
    articles_json = os.path.join(ARTICLES_PATH, "articles.json")
    articles_csv = os.path.join(ARTICLES_PATH, "articles.csv")
    
    if not os.path.exists(articles_json) and not os.path.exists(articles_csv):
        print("\n✗ 未找到已爬取的文章文件！")
        print(f"请先使用功能3批量爬取文章（文件应保存在: {ARTICLES_PATH}/articles.json 或 articles.csv）")
        return
    
    # 确定文件格式
    save_format = "json" if os.path.exists(articles_json) else "csv"
    articles_file = articles_json if save_format == "json" else articles_csv
    
    print(f"\n已找到文章文件: {articles_file}")
    
    # 读取已爬取的文章
    articles = []
    try:
        if save_format == "json":
            with open(articles_file, "r", encoding="utf-8") as f:
                articles = json.load(f)
        else:  # csv
            import csv
            with open(articles_file, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    articles.append({
                        "news_id": row.get("文章ID", ""),
                        "title": row.get("标题", ""),
                        "news_url": row.get("文章URL", ""),
                        "publish_time": row.get("发布时间", ""),
                    })
        
        if not articles:
            print("\n✗ 文章文件为空！")
            return
    except Exception as e:
        print(f"\n✗ 读取文章文件失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return
    
    print(f"\n已找到 {len(articles)} 篇已爬取的文章")
    
    # 询问Token URL
    print("\n【获取详细信息需要Token】")
    print("⚠ 重要提示：")
    print("   - 获取详细信息需要Token（需通过Reqable抓包获取）")
    print("   - 获取详细信息会显著增加时间（每篇文章3-7秒延时）")
    print("   - 获取详细信息会增加账号被封禁的风险（需要调用微信后台API）")
    print("\n请按照以下步骤操作：")
    print("1. 打开Reqable抓包工具，开始抓包")
    print("2. 在微信PC端打开公众号主页（使用功能2获取的主页URL）")
    print("3. 在Reqable中找到请求URL（包含 __biz, uin, key, pass_ticket 参数）")
    print("4. 复制完整URL")
    token_url = input("\n请输入从Reqable中复制的Token URL: ").strip()
    if not token_url:
        print("✗ Token URL不能为空")
        return
    
    # 初始化详细信息获取器
    try:
        fetcher = ArticleListFetcher()
        if not fetcher.parse_token_from_url(token_url):
            print("✗ Token URL解析失败，请检查URL格式是否正确")
            return
    except Exception as e:
        print(f"\n✗ Token解析失败: {str(e)}")
        return
    
    # 初始化详细信息存储管理器
    details_storage = ArticleDetailsStorage(ARTICLES_PATH, save_format)
    
    # 检查已存在的详细信息（用于断点续传）
    existing_details = set()
    try:
        details_file = details_storage.get_file_path()
        if details_file.exists():
            if save_format == "json":
                with open(details_file, "r", encoding="utf-8") as f:
                    existing = json.load(f)
                    existing_details = {item.get("article_id") for item in existing if item.get("article_id")}
            else:  # csv
                import csv
                with open(details_file, "r", encoding="utf-8-sig", newline="") as f:
                    reader = csv.DictReader(f)
                    existing_details = {row.get("文章ID") for row in reader if row.get("文章ID")}
            
            if existing_details:
                print(f"\n已找到 {len(existing_details)} 篇已有详细信息的文章，将自动跳过")
    except Exception as e:
        logger.warning(f"读取已有详细信息失败: {str(e)}")
    
    print(f"\n开始获取 {len(articles)} 篇文章的详细信息...")
    print("（程序会自动跳过已有详细信息的文章，支持断点续传）")
    print(f"（详细信息将保存到: {details_file}）")
    print("⚠ 注意：由于需要调用微信API，每篇文章需要3-7秒延时，请耐心等待...")
    
    # 导入爬虫用于获取HTML
    from official_account_crawler import WeChatNewsCrawler
    
    success_count = 0
    skipped_count = 0
    failed_count = 0
    
    for idx, article in enumerate(articles, 1):
        article_id = article.get("news_id") or article.get("文章ID", "")
        article_url = article.get("news_url") or article.get("文章URL", "")
        article_title = article.get("title") or article.get("标题", "未知标题")
        publish_time = article.get("publish_time") or article.get("发布时间", "")
        
        if not article_url:
            print(f"\n[{idx}/{len(articles)}] ⚠ 跳过: {article_title} (无URL)")
            failed_count += 1
            continue
        
        # 检查是否已有详细信息（断点续传）
        if article_id and article_id in existing_details:
            print(f"\n[{idx}/{len(articles)}] ⏭ 跳过（已有详细信息）: {article_title}")
            skipped_count += 1
            continue
        
        try:
            print(f"\n[{idx}/{len(articles)}] 正在获取: {article_title}")
            
            # 获取文章HTML内容
            crawler = WeChatNewsCrawler(article_url, save_path="temp/")
            html_content = crawler.fetch_content()
            
            # 获取详细信息
            details_info = fetcher.get_article_details(article_url, article_title, html_content)
            
            if details_info:
                # 保存详细信息
                details_storage.append_details(
                    article_id,
                    article_title,
                    article_url,
                    publish_time,
                    details_info
                )
                
                read_num = details_info.get("read_num", 0)
                like_num = details_info.get("like_num", 0)
                print(f"  ✓ 成功: 阅读量={read_num}, 点赞数={like_num}")
                success_count += 1
            else:
                print(f"  ✗ 失败: 无法获取详细信息（可能是token过期或请求被限制）")
                failed_count += 1
                
        except Exception as e:
            print(f"  ✗ 失败: {str(e)}")
            failed_count += 1
            import traceback
            logger.error(f"获取文章详细信息失败: {str(e)}\n{traceback.format_exc()}")
    
    # 显示统计结果
    print(f"\n" + "=" * 60)
    print(f"获取完成统计:")
    print(f"  ✓ 成功: {success_count} 篇")
    if skipped_count > 0:
        print(f"  ⏭ 跳过（已有）: {skipped_count} 篇")
    print(f"  ✗ 失败: {failed_count} 篇")
    print(f"  总计: {len(articles)} 篇")
    print("=" * 60)
    
    print(f"\n详细信息已保存到: {details_file}")
    
    if failed_count > 0:
        print(f"\n⚠ 有 {failed_count} 篇文章获取详细信息失败")
        print("   可能的原因：")
        print("   - Token已过期，需要重新获取Token")
        print("   - 请求过于频繁，被微信限制")
        print("   - 网络问题或文章URL无效")
        print("\n   建议：稍后重新运行功能4，程序会自动跳过已成功获取的文章")


def main():
    """主菜单"""
    ensure_data_dir()
    
    menu_text = """
╔═══════════════════════════════════════════════════════════╗
║           微信公众号文章爬虫 - 主程序                       ║
╚═══════════════════════════════════════════════════════════╝

请选择功能：

  1. 爬取单篇文章
  2. 获取公众号已发布的文章列表（需要Reqable抓包获取Token）
  3. 批量下载公众号文章内容（需要先执行功能2）
  4. 获取已爬取文章的详细信息（阅读量、点赞数等，需要Token）

  0. 退出程序

"""
    
    while True:
        print(menu_text)
        choice = input("请输入功能数字（0-4）: ").strip()
        
        if choice == "1":
            crawl_single_article()
            input("\n按回车键返回主菜单...")
            print()
            
        elif choice == "2":
            get_article_list()
            input("\n按回车键返回主菜单...")
            print()
            
        elif choice == "3":
            batch_download_articles()
            input("\n按回车键返回主菜单...")
            print()
            
        elif choice == "4":
            fetch_article_details()
            input("\n按回车键返回主菜单...")
            print()
            
        elif choice == "0":
            print("\n已退出程序，再见！")
            break
            
        else:
            print("\n✗ 无效选择，请输入 0-4 之间的数字\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序已中断，再见！")
    except Exception as e:
        print(f"\n✗ 程序运行出错: {str(e)}")
        print("请检查网络连接和依赖是否安装完整")
        import traceback
        traceback.print_exc()