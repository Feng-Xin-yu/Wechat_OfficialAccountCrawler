# -*- coding: utf-8 -*-
"""
存储管理模块
负责将爬取的文章整合保存到统一的JSON或CSV文件中
"""

import csv
import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class ArticleStorage:
    """文章存储管理器，将所有文章整合到一个文件中"""
    
    def __init__(self, save_path: str, save_format: str = "json"):
        """
        初始化存储管理器
        
        Args:
            save_path: 保存路径
            save_format: 保存格式，"json" 或 "csv"
        """
        self.save_path = Path(save_path)
        self.save_format = save_format
        self.save_path.mkdir(parents=True, exist_ok=True)
        
        # 根据格式确定文件名
        if save_format == "json":
            self.file_path = self.save_path / "articles.json"
        else:  # csv
            self.file_path = self.save_path / "articles.csv"
        
        # 初始化文件（如果不存在）
        if not self.file_path.exists():
            if save_format == "json":
                # JSON文件：初始化为空数组
                self.file_path.write_text("[]", encoding="utf-8")
            else:  # csv
                # CSV文件：写入表头
                self._write_csv_header()
    
    def _write_csv_header(self):
        """写入CSV文件表头"""
        fieldnames = [
            "文章ID", "标题", "文章URL", "作者", "发布时间",
            "文本内容", "图片URL", "视频URL", "结构化内容"
        ]
        with open(self.file_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
    
    def _clean_text(self, text: str) -> str:
        """清理文本，替换换行符和多余空格"""
        if not text:
            return ""
        text = text.replace("\n", " ").replace("\r", " ")
        import re
        text = re.sub(r"\s+", " ", text)
        return text.strip()
    
    def _article_to_dict(self, news_item_dict: Dict) -> Dict:
        """将NewsItem字典转换为存储格式"""
        # 处理文本列表，清理每个文本项
        texts_list = [self._clean_text(t) for t in news_item_dict.get("texts", []) if t.strip()]
        texts_str = " | ".join(texts_list)
        images_str = " | ".join(news_item_dict.get("images", []))
        videos_str = " | ".join(news_item_dict.get("videos", []))
        
        # 清理标题和作者信息
        title = self._clean_text(news_item_dict.get("title", ""))
        author = self._clean_text(news_item_dict.get("meta_info", {}).get("author_name", ""))
        
        # 准备行数据（CSV格式）
        row_data = {
            "文章ID": news_item_dict.get("news_id", ""),
            "标题": title,
            "文章URL": news_item_dict.get("news_url", ""),
            "作者": author,
            "发布时间": news_item_dict.get("meta_info", {}).get("publish_time", ""),
            "文本内容": texts_str,
            "图片URL": images_str,
            "视频URL": videos_str,
            "结构化内容": json.dumps(news_item_dict.get("contents", []), ensure_ascii=False),
        }
        
        return row_data
    
    def append_article(self, news_item_dict: Dict):
        """
        追加一篇文章到文件
        
        Args:
            news_item_dict: NewsItem的字典表示
        """
        try:
            if self.save_format == "json":
                # JSON格式：读取现有数据，追加新项，重新写入
                if self.file_path.exists() and self.file_path.stat().st_size > 2:  # 大于"[]"
                    with open(self.file_path, "r", encoding="utf-8") as f:
                        articles = json.load(f)
                else:
                    articles = []
                
                articles.append(news_item_dict)
                
                with open(self.file_path, "w", encoding="utf-8") as f:
                    json.dump(articles, f, ensure_ascii=False, indent=2)
            else:  # csv
                # CSV格式：追加一行
                row_data = self._article_to_dict(news_item_dict)
                with open(self.file_path, "a", encoding="utf-8-sig", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=row_data.keys())
                    writer.writerow(row_data)
            
            logger.debug(f"文章已追加到: {self.file_path}")
        except Exception as e:
            logger.error(f"追加文章失败: {str(e)}")
            raise
    
    def get_file_path(self) -> Path:
        """获取保存文件的路径"""
        return self.file_path


class FailedUrlStorage:
    """失败URL存储管理器，实时追加失败的URL"""
    
    def __init__(self, lists_path: str):
        """
        初始化失败URL存储管理器
        
        Args:
            lists_path: 列表文件保存路径
        """
        self.lists_path = Path(lists_path)
        self.lists_path.mkdir(parents=True, exist_ok=True)
        self.file_path = self.lists_path / "failed_urls.json"
        
        # 初始化文件（如果不存在）
        if not self.file_path.exists():
            self._init_file()
    
    def _init_file(self):
        """初始化失败URL文件"""
        initial_data = {
            "total_failed": 0,
            "forwarded_count": 0,
            "other_failed_count": 0,
            "last_updated": "",
            "forwarded_articles": [],
            "other_failed_articles": [],
            "all_failed_articles": []
        }
        with open(self.file_path, "w", encoding="utf-8") as f:
            json.dump(initial_data, f, ensure_ascii=False, indent=2)
    
    def append_failed(self, failed_info: Dict):
        """
        实时追加一条失败记录
        
        Args:
            failed_info: 失败信息字典，包含 url, title, article_id, error, error_type 等
        """
        try:
            # 读取现有数据
            if self.file_path.exists() and self.file_path.stat().st_size > 100:  # 大于初始空数据
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            else:
                data = {
                    "total_failed": 0,
                    "forwarded_count": 0,
                    "other_failed_count": 0,
                    "last_updated": "",
                    "forwarded_articles": [],
                    "other_failed_articles": [],
                    "all_failed_articles": []
                }
            
            # 追加失败信息
            error_type = failed_info.get("error_type", "unknown")
            if error_type == "forwarded":
                data["forwarded_articles"].append(failed_info)
                data["forwarded_count"] = len(data["forwarded_articles"])
            else:
                data["other_failed_articles"].append(failed_info)
                data["other_failed_count"] = len(data["other_failed_articles"])
            
            data["all_failed_articles"].append(failed_info)
            data["total_failed"] = len(data["all_failed_articles"])
            data["last_updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
            
            # 重新写入文件
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            logger.debug(f"失败URL已追加到: {self.file_path}")
        except Exception as e:
            logger.error(f"追加失败URL失败: {str(e)}")
            raise
    
    def get_file_path(self) -> Path:
        """获取失败URL文件路径"""
        return self.file_path
