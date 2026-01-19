# -*- coding: utf-8 -*-
"""
测试导入模块是否成功
"""

try:
    from official_account_crawler import WeChatNewsCrawler, BatchCrawler, ArticleListFetcher
    print("✓ 导入成功！爬虫已准备就绪。")
    print("\n可用模块：")
    print("  - WeChatNewsCrawler: 单篇文章爬取")
    print("  - BatchCrawler: 批量爬取")
    print("  - ArticleListFetcher: 文章列表获取")
    print("\n你可以开始使用爬虫了！")
except ImportError as e:
    print(f"✗ 导入失败: {e}")
    print("\n请检查依赖是否安装完整：")
    print("  pip install -r requirements.txt")
