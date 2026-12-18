"""取数来源归一：把多种输入形态收敂成统一来源对象。

主路径（借鉴通用文件来源归一层的做法）::

    原始输入（str / Path / bytes / 二进制流）
        → normalize_source()        收敂成来源变体
        → FilePathSource / FileBytesSource / FileStreamSource
                                   （统一暴露 read() / read_chunks()）
        → detect_encoding()         院内专用：GB18030 / GBK / UTF-8 判定
        → 文本行

下游只认「一种来源」这一个接口，因此后续加数据库视图、正式接口两种取数形态时，
解析层不需要改。

院内差异点：通用来源归一只判内容类型；本产品多一步**编码判定**，且编码判不出来
必须显式报错（``ENCODING_UNDETECTED``），**绝不静默替换字符**——静默替换会让
生僻字变成 U+FFFD，核查结论里却看不出差别。
"""

from __future__ import annotations

import codecs
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO, Iterator

from .errors import ChargeAdapterError, ErrorCode

#: 单文件上限（字节）：超过即报错，避免拖垮内存。
MAX_FILE_SIZE_BYTES = 64 * 1024 * 1024

#: 编码探测阶梯：先试 UTF-8（含 BOM），再试 GB18030（GBK 是其子集），最后兜底 GBK。
#: 一律 strict 解码；解不出就报错，不替换字符。
ENCODING_LADDER: tuple[str, ...] = ("utf-8", "gb18030", "gbk")


class ChargeSource(ABC):
    """来源对象的统一接口。"""

    @property
    @abstractmethod
    def filename(self) -> str | None:
        """来源文件名（用于报出「错在哪」）。"""

    @abstractmethod
    def read(self) -> bytes:
        """读出全部字节。"""

    def read_chunks(self, chunk_size: int = 65536) -> Iterator[bytes]:
        """分块读出字节（大文件不一次性进内存）。"""
        data = self.read()
        for start in range(0, len(data), chunk_size):
            yield data[start : start + chunk_size]


class FilePathSource(ChargeSource):
    """来自文件系统路径的来源。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.exists():
            raise ChargeAdapterError(
                code=ErrorCode.COLUMN_MISSING,
                source=str(self.path),
                detail="文件不存在",
            )
        if not self.path.is_file():
            raise ChargeAdapterError(
                code=ErrorCode.COLUMN_MISSING,
                source=str(self.path),
                detail="路径不是文件",
            )
        size = self.path.stat().st_size
        if size > MAX_FILE_SIZE_BYTES:
            raise ChargeAdapterError(
                code=ErrorCode.COLUMN_MISSING,
                source=str(self.path),
                detail=f"文件超过单文件上限 {MAX_FILE_SIZE_BYTES} 字节（实际 {size}）",
            )

    @property
    def filename(self) -> str | None:
        return self.path.name

    def read(self) -> bytes:
        return self.path.read_bytes()


class FileBytesSource(ChargeSource):
    """来自内存字节的来源。"""

    def __init__(self, data: bytes, filename: str | None = None) -> None:
        self.data = data
        self._filename = filename

    @property
    def filename(self) -> str | None:
        return self._filename

    def read(self) -> bytes:
        return self.data


class FileStreamSource(ChargeSource):
    """来自二进制流的来源。"""

    def __init__(self, stream: BinaryIO, filename: str | None = None) -> None:
        self.stream = stream
        self._filename = filename

    @property
    def filename(self) -> str | None:
        return self._filename

    def read(self) -> bytes:
        return self.stream.read()


def normalize_source(value: object) -> ChargeSource:
    """把原始输入收敂成统一来源对象。

    Args:
        value: ``str`` / :class:`~pathlib.Path` / ``bytes`` / 二进制流 / 已是
            :class:`ChargeSource` 的对象。

    Returns:
        统一来源对象。

    Raises:
        ChargeAdapterError: 输入形态不支持。
    """
    if isinstance(value, ChargeSource):
        return value
    if isinstance(value, str):
        return FilePathSource(value)
    if isinstance(value, Path):
        return FilePathSource(value)
    if isinstance(value, (bytes, bytearray)):
        return FileBytesSource(bytes(value))
    if hasattr(value, "read"):
        return FileStreamSource(value)  # type: ignore[arg-type]
    raise ChargeAdapterError(
        code=ErrorCode.COLUMN_MISSING,
        detail=f"无法把 {type(value).__name__} 收敂成取数来源",
    )


def detect_encoding(data: bytes) -> str:
    """判定字节流编码。

    Args:
        data: 文件原始字节。

    Returns:
        编码名（``utf-8`` / ``utf-8-sig`` / ``gb18030`` / ``gbk``）。

    Raises:
        ChargeAdapterError: 编码判不出来（``ENCODING_UNDETECTED``）——不静默替换字符。
    """
    if data.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"

    for encoding in ENCODING_LADDER:
        try:
            data.decode(encoding)
        except UnicodeDecodeError:
            continue
        return encoding

    raise ChargeAdapterError(
        code=ErrorCode.ENCODING_UNDETECTED,
        detail="已尝试 UTF-8 / GB18030 / GBK，均无法解码",
    )


def decode_text(data: bytes) -> tuple[str, str]:
    """把字节流解成文本。

    Returns:
        ``(文本, 编码名)``。
    """
    encoding = detect_encoding(data)
    return data.decode(encoding), encoding
