# -*- coding: utf-8 -*-
from __future__ import annotations

import csv
import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Literal, Optional, Type

from tenacity import Retrying, stop_after_attempt, wait_fixed

from .fetchers import CurlCffiFetcher, FetchRequest, FetchStrategy, RequestsFetcher
from .models import ContentItem, NewsItem, NewsMetaInfo, RequestHeaders


class BaseNewsCrawler(ABC):
    """
    Template for news crawlers.

    Subclasses implement platform-specific parsing while reusing the shared
    fetching, validation, and persistence logic.
    """

    headers_model: Type[RequestHeaders] = RequestHeaders
    fetch_strategy: Type[FetchStrategy] = RequestsFetcher
    fetch_attempts: int = 3
    fetch_wait_seconds: float = 1.0
    fetch_timeout: float = 30.0  # 增加超时时间到30秒，避免批量爬取时网络不稳定导致超时
    persist_by_default: bool = True

    def __init__(
        self,
        new_url: str,
        save_path: str = "data/",
        headers: Optional[RequestHeaders] = None,
        fetcher: Optional[FetchStrategy] = None,
    ):
        self.new_url = new_url
        self.url = new_url  # Compatibility with legacy usages
        self.save_path = Path(save_path)
        self.headers_model_instance = headers or self.headers_model()
        self.headers = self.headers_model_instance.to_http_headers()
        self.fetcher = fetcher or self.create_fetcher()
        self.logger = logging.getLogger(self.__class__.__name__)
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
            )
            self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)

    # ---------------------------------------------------------------------- #
    # Fetching
    # ---------------------------------------------------------------------- #
    def create_fetcher(self) -> FetchStrategy:
        """Instantiate the fetch strategy used for this crawler."""
        return self.fetch_strategy()

    def build_fetch_request(self) -> FetchRequest:
        """Produce the request parameters for the fetcher."""
        return FetchRequest(
            url=self.new_url,
            headers=self.headers,
            timeout=self.fetch_timeout,
        )

    def fetch_content(self) -> str:
        """Fetch remote HTML with retry semantics."""
        request = self.build_fetch_request()
        retryer = Retrying(
            stop=stop_after_attempt(self.fetch_attempts),
            wait=wait_fixed(self.fetch_wait_seconds),
            reraise=True,
        )
        return retryer(self._fetch_once, request)

    def _fetch_once(self, request: FetchRequest) -> str:
        self.logger.info("Start to fetch content from %s", request.url)
        return self.fetcher.fetch(request)

    # ---------------------------------------------------------------------- #
    # Parsing
    # ---------------------------------------------------------------------- #
    @abstractmethod
    def parse_content(self, html: str) -> NewsItem:
        """Convert raw HTML into a NewsItem."""

    # ---------------------------------------------------------------------- #
    # Validation & persistence
    # ---------------------------------------------------------------------- #
    def validate_item(self, news_item: NewsItem) -> None:
        """Ensure crawled content is non-empty."""
        if not news_item.contents and not news_item.texts:
            raise ValueError(f"Empty content for article: {news_item.title}")

    def save_as_json(self, news_item: NewsItem) -> Path:
        """Persist the NewsItem as JSON."""
        self.save_path.mkdir(parents=True, exist_ok=True)
        path = self.save_path / f"{self.get_article_id()}.json"
        path.write_text(
            json.dumps(news_item.to_dict(), ensure_ascii=False, indent=4),
            encoding="utf-8",
        )
        return path

    def save_as_csv(self, news_item: NewsItem) -> Path:
        """Persist the NewsItem as CSV."""
        self.save_path.mkdir(parents=True, exist_ok=True)
        path = self.save_path / f"{self.get_article_id()}.csv"
        
        # 准备CSV数据
        data_dict = news_item.to_dict()
        
        # 处理文本内容：将换行符替换为空格，多个空格合并为一个
        def clean_text(text: str) -> str:
            """清理文本，替换换行符和多余空格"""
            if not text:
                return ""
            # 替换换行符为空格
            text = text.replace("\n", " ").replace("\r", " ")
            # 合并多个空格为一个
            import re
            text = re.sub(r"\s+", " ", text)
            return text.strip()
        
        # 将contents列表转换为字符串（JSON格式）
        contents_str = json.dumps(data_dict.get("contents", []), ensure_ascii=False)
        # 处理文本列表，清理每个文本项
        texts_list = [clean_text(t) for t in data_dict.get("texts", []) if t.strip()]
        texts_str = " | ".join(texts_list)
        images_str = " | ".join(data_dict.get("images", []))
        videos_str = " | ".join(data_dict.get("videos", []))
        
        # 清理标题和作者信息
        title = clean_text(data_dict.get("title", ""))
        author = clean_text(data_dict.get("meta_info", {}).get("author_name", ""))
        
        # 准备行数据
        row_data = {
            "文章ID": data_dict.get("news_id", ""),
            "标题": title,
            "文章URL": data_dict.get("news_url", ""),
            "作者": author,
            "发布时间": data_dict.get("meta_info", {}).get("publish_time", ""),
            "文本内容": texts_str,
            "图片URL": images_str,
            "视频URL": videos_str,
            "结构化内容": contents_str,
        }
        
        # 写入CSV文件（使用utf-8-sig编码，Excel可以正确识别）
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=row_data.keys())
            writer.writeheader()
            writer.writerow(row_data)
        
        return path

    def run(
        self, 
        persist: Optional[bool] = None,
        save_format: Literal["json", "csv"] = "json"
    ) -> NewsItem:
        """Full crawling pipeline.
        
        Args:
            persist: Whether to save the result. If None, uses persist_by_default.
            save_format: Save format, can be "json" or "csv". Default is "json".
        """
        should_persist = self.persist_by_default if persist is None else persist
        html = self.fetch_content()
        news_item = self.parse_content(html)
        self.validate_item(news_item)
        
        if should_persist:
            if save_format == "json":
                json_path = self.save_as_json(news_item)
                self.logger.info("Saved as JSON: %s", json_path)
            elif save_format == "csv":
                csv_path = self.save_as_csv(news_item)
                self.logger.info("Saved as CSV: %s", csv_path)
        
        self.logger.info("Success to get content from %s", self.new_url)
        return news_item

    # ---------------------------------------------------------------------- #
    # Helpers
    # ---------------------------------------------------------------------- #
    @abstractmethod
    def get_article_id(self) -> str:
        """Return the unique identifier used for persistence."""

    def get_save_json_path(self) -> str:
        """Compute the output path for the JSON artifact."""
        return str(self.save_path / f"{self.get_article_id()}.json")

    def compose_news_item(
        self,
        *,
        title: str,
        meta_info: NewsMetaInfo,
        contents: list[ContentItem],
        subtitle: Optional[str] = None,
        news_id: Optional[str] = None,
        extra: Optional[dict] = None,
    ) -> NewsItem:
        """Utility for composing a NewsItem with derived fields."""
        return NewsItem(
            title=title,
            subtitle=subtitle,
            news_url=self.new_url,
            news_id=news_id or self.get_article_id(),
            meta_info=meta_info,
            contents=contents,
            extra=extra or {},
        )

    # Legacy compatibility -------------------------------------------------- #
    def init_logger(self) -> None:
        """Legacy no-op kept for backwards compatibility."""
        # Historically each crawler exposed init_logger; retain with base logging.
        return None

