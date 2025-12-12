"""
Tests for document parsers.
"""
import pytest
import asyncio
from backend.src.parsers.universal_parser import UniversalParser


@pytest.mark.asyncio
async def test_parse_text():
    """Test parsing a simple text file."""
    parser = UniversalParser()
    content = b"This is a test document.\n\nIt has multiple paragraphs.\n\nAnd some content."
    
    result = await parser.parse(content, mime_type="text/plain", filename="test.txt")
    
    assert result is not None
    assert isinstance(result, dict)
    assert "paragraphs" in result
    assert "headings" in result
    assert "tables" in result
    assert "lists" in result
    assert "metadata" in result
    
    # Should have paragraphs
    assert len(result["paragraphs"]) > 0
    assert result["paragraphs"][0]["text"] is not None


@pytest.mark.asyncio
async def test_parse_json():
    """Test parsing a JSON file."""
    parser = UniversalParser()
    content = b'{"name": "test", "description": "This is a test document", "content": "Some content here"}'
    
    result = await parser.parse(content, mime_type="application/json", filename="test.json")
    
    assert result is not None
    assert isinstance(result, dict)
    assert "paragraphs" in result
    # JSON should be converted to text paragraphs
    assert len(result["paragraphs"]) > 0


@pytest.mark.asyncio
async def test_parse_empty_content():
    """Test that empty content raises an error."""
    parser = UniversalParser()
    content = b""
    
    with pytest.raises(ValueError, match="Content cannot be empty"):
        await parser.parse(content, mime_type="text/plain")


@pytest.mark.asyncio
async def test_parse_consistent_structure():
    """Test that parser always returns consistent structure."""
    parser = UniversalParser()
    content = b"Test content"
    
    result = await parser.parse(content, mime_type="text/plain")
    
    # Should always have these keys
    required_keys = ["headings", "paragraphs", "tables", "lists", "metadata"]
    for key in required_keys:
        assert key in result, f"Missing key: {key}"
        assert isinstance(result[key], list) or isinstance(result[key], dict)


@pytest.mark.asyncio
async def test_parse_csv():
    """Test parsing a CSV file."""
    parser = UniversalParser()
    content = b"Name,Age,City\nJuan,30,Madrid\nMaria,25,Barcelona"
    
    result = await parser.parse(content, mime_type="text/csv", filename="test.csv")
    
    assert result is not None
    assert isinstance(result, dict)
    # CSV should have tables or paragraphs
    assert len(result["tables"]) > 0 or len(result["paragraphs"]) > 0


@pytest.mark.asyncio
async def test_parse_xml():
    """Test parsing an XML file."""
    parser = UniversalParser()
    content = b'<?xml version="1.0"?><document><title>Test</title><content>Content here</content></document>'
    
    result = await parser.parse(content, mime_type="application/xml", filename="test.xml")
    
    assert result is not None
    assert isinstance(result, dict)
    assert "paragraphs" in result or "headings" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

