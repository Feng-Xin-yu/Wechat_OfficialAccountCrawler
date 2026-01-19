# -*- coding: utf-8 -*-
"""
文章详细信息存储管理模块
负责将文章的阅读量、点赞数等详细信息单独保存
"""

import csv
import json
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class ArticleDetailsStorage:
    """文章详细信息存储管理器，将详细信息单独保存到统一文件中"""
    
    def __init__(self, save_path: str, save_format: str = "json"):
        """
        初始化详细信息存储管理器
        
        Args:
            save_path: 保存路径（lists目录）
            save_format: 保存格式，"json" 或 "csv"
        """
        self.save_path = Path(save_path)
        self.save_format = save_format
        self.save_path.mkdir(parents=True, exist_ok=True)
        
        # 根据格式确定文件名
        if save_format == "json":
            self.file_path = self.save_path / "article_details.json"
        else:  # csv
            self.file_path = self.save_path / "article_details.csv"
        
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
            "文章ID", "标题", "文章URL", "发布时间",
            "阅读量", "点赞数", "转发数", "在看数",
            "评论数", "评论详情"
        ]
        with open(self.file_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
    
    def append_details(self, article_id: str, article_title: str, article_url: str, 
                       publish_time: str, details: Dict):
        """
        追加一条详细信息记录到文件
        
        Args:
            article_id: 文章ID
            article_title: 文章标题
            article_url: 文章URL
            publish_time: 发布时间
            details: 详细信息字典，包含 read_num, like_num, share_num, show_read, comments 等
        """
        try:
            if self.save_format == "json":
                # JSON格式：读取现有数据，追加新项，重新写入
                if self.file_path.exists() and self.file_path.stat().st_size > 2:  # 大于"[]"
                    with open(self.file_path, "r", encoding="utf-8") as f:
                        details_list = json.load(f)
                else:
                    details_list = []
                
                # 准备详细信息记录
                detail_record = {
                    "article_id": article_id,
                    "title": article_title,
                    "url": article_url,
                    "publish_time": publish_time,
                    "read_num": details.get("read_num", 0),
                    "like_num": details.get("like_num", 0),
                    "share_num": details.get("share_num", 0),
                    "show_read": details.get("show_read", 0),
                    "comment_count": len(details.get("comments", [])),
                    "comments": details.get("comments", []),
                    "comment_likes": details.get("comment_likes", []),
                    "crawl_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
                
                details_list.append(detail_record)
                
                with open(self.file_path, "w", encoding="utf-8") as f:
                    json.dump(details_list, f, ensure_ascii=False, indent=2)
            else:  # csv
                # CSV格式：追加一行
                # 处理评论（转换为JSON字符串）
                comments_str = json.dumps(
                    [{"content": c, "like_num": details.get("comment_likes", [])[i] if i < len(details.get("comment_likes", [])) else 0}
                     for i, c in enumerate(details.get("comments", []))],
                    ensure_ascii=False
                )
                
                row_data = {
                    "文章ID": article_id,
                    "标题": article_title,
                    "文章URL": article_url,
                    "发布时间": publish_time,
                    "阅读量": details.get("read_num", 0),
                    "点赞数": details.get("like_num", 0),
                    "转发数": details.get("share_num", 0),
                    "在看数": details.get("show_read", 0),
                    "评论数": len(details.get("comments", [])),
                    "评论详情": comments_str,
                }
                
                with open(self.file_path, "a", encoding="utf-8-sig", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=row_data.keys())
                    writer.writerow(row_data)
            
            logger.debug(f"文章详细信息已追加到: {self.file_path}")
        except Exception as e:
            logger.error(f"追加文章详细信息失败: {str(e)}")
            raise
    
    def get_file_path(self) -> Path:
        """获取保存文件的路径"""
        return self.file_path
