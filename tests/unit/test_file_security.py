"""T2-S1/S3：文件名清洗与伪造后缀识别。"""

from app.services.file_security import safe_filename, sniff_suffix, suffix_of


def test_filename_sanitization():
    """T2-S1：路径穿越、特殊字符、超长名。"""
    assert safe_filename("../../etc/passwd") == "passwd"
    assert ".." not in safe_filename("..\\evil..pdf")
    assert "<" not in safe_filename("a<b>c.pdf")
    assert len(safe_filename("x" * 300 + ".pdf")) <= 120


def test_sniff_suffix():
    """T2-S3：伪造后缀识别。"""
    assert sniff_suffix(b"%PDF-1.4\n...") == ".pdf"
    assert sniff_suffix(b"MZ\x90\x00") is None
    assert suffix_of("a.PDF") == ".pdf"
