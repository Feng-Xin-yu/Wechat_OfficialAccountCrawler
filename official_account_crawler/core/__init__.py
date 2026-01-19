# -*- coding: utf-8 -*-
"""
核心基础类
"""

from .base import BaseNewsCrawler
from .fetchers import CurlCffiFetcher, FetchRequest, FetchStrategy, RequestsFetcher
from .models import (
    DEFAULT_USER_AGENT,
    ContentItem,
    ContentType,
    NewsItem,
    NewsMetaInfo,
    RequestHeaders,
)
from .protocols import ContentParser

__all__ = [
    "BaseNewsCrawler",
    "ContentItem",
    "ContentParser",
    "ContentType",
    "CurlCffiFetcher",
    "DEFAULT_USER_AGENT",
    "FetchRequest",
    "FetchStrategy",
    "NewsItem",
    "NewsMetaInfo",
    "RequestHeaders",
    "RequestsFetcher",
]

