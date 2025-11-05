#!/usr/bin/env python3
"""
Kindle to Notion Highlights Importer

This script parses a Kindle clippings.txt file and imports highlights into a Notion database.
Each book gets its own page with formatted highlights.
"""

import re
import sys
import random
import requests
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from thefuzz import fuzz
from notion_client import Client
from notion_client.errors import APIResponseError


@dataclass
class Highlight:
    """Represents a single Kindle highlight"""
    text: str
    location: int
    page: Optional[int] = None

    def __eq__(self, other):
        """Compare highlights by text content only"""
        if not isinstance(other, Highlight):
            return False
        return self.text.strip() == other.text.strip()

    def __hash__(self):
        return hash(self.text.strip())


@dataclass
class BookMetadata:
    """Metadata about a book from external APIs"""
    cover_url: Optional[str] = None
    description: Optional[str] = None
    categories: List[str] = None

    def __post_init__(self):
        if self.categories is None:
            self.categories = []


@dataclass
class Book:
    """Represents a book with its highlights"""
    title: str
    author: str
    highlights: List[Highlight]
    metadata: Optional[BookMetadata] = None


class BookMetadataFetcher:
    """Fetches book metadata from Google Books API"""

    GOOGLE_BOOKS_API = "https://www.googleapis.com/books/v1/volumes"

    # Unicode ranges for common emojis
    EMOJI_RANGES = [
        (0x1F600, 0x1F64F),  # Emoticons
        (0x1F300, 0x1F5FF),  # Misc Symbols and Pictographs
        (0x1F680, 0x1F6FF),  # Transport and Map
        (0x1F900, 0x1F9FF),  # Supplemental Symbols and Pictographs
        (0x2600, 0x26FF),    # Misc symbols
        (0x2700, 0x27BF),    # Dingbats
    ]

    @staticmethod
    def fetch_metadata(title: str, author: str) -> BookMetadata:
        """Fetch book metadata from Google Books API"""
        try:
            # Search for the book
            query = f"{title} {author}".strip()
            params = {
                'q': query,
                'maxResults': 1
            }

            response = requests.get(
                BookMetadataFetcher.GOOGLE_BOOKS_API,
                params=params,
                timeout=5
            )

            if response.status_code != 200:
                return BookMetadata()

            data = response.json()

            if not data.get('items'):
                return BookMetadata()

            book_info = data['items'][0].get('volumeInfo', {})

            # Extract cover URL
            cover_url = None
            image_links = book_info.get('imageLinks', {})
            # Try to get the highest quality image
            for size in ['extraLarge', 'large', 'medium', 'small', 'thumbnail']:
                if size in image_links:
                    cover_url = image_links[size]
                    # Use HTTPS
                    if cover_url:
                        cover_url = cover_url.replace('http:', 'https:')
                    break

            # Extract description
            description = book_info.get('description', '')
            # Truncate if too long (Notion has limits)
            if description and len(description) > 2000:
                description = description[:1997] + "..."

            # Extract categories
            categories = book_info.get('categories', [])

            return BookMetadata(
                cover_url=cover_url,
                description=description,
                categories=categories
            )

        except Exception as e:
            print(f"   ℹ️  Could not fetch metadata: {e}")
            return BookMetadata()

    @staticmethod
    def get_random_emoji() -> str:
        """Get a random emoji"""
        # Pick a random range
        emoji_range = random.choice(BookMetadataFetcher.EMOJI_RANGES)
        # Pick a random code point from that range
        code_point = random.randint(emoji_range[0], emoji_range[1])
        # Convert to emoji character
        return chr(code_point)


class KindleClippingsParser:
    """Parser for Kindle clippings.txt files"""

    SEPARATOR = "=========="

    @staticmethod
    def sanitize_text(text: str) -> str:
        """Remove problematic Unicode characters that can't be serialized to JSON"""
        if not text:
            return text

        # Remove ALL surrogate characters (both high and low)
        cleaned = ""
        for char in text:
            code_point = ord(char)
            # Skip surrogate range entirely (0xD800-0xDFFF)
            if 0xD800 <= code_point <= 0xDFFF:
                continue
            # Skip control characters except newline, tab, carriage return
            if code_point < 32 and code_point not in (9, 10, 13):
                continue
            cleaned += char

        return cleaned

    @staticmethod
    def parse_file(filepath: str) -> List[Book]:
        """Parse a Kindle clippings.txt file and return a list of books"""
        try:
            # Use errors='replace' to handle invalid Unicode gracefully
            with open(filepath, 'r', encoding='utf-8-sig', errors='replace') as f:
                content = f.read()

            # Sanitize the content to remove problematic characters
            content = KindleClippingsParser.sanitize_text(content)

        except FileNotFoundError:
            print(f"❌ Error: File not found: {filepath}")
            sys.exit(1)
        except Exception as e:
            print(f"❌ Error reading file: {e}")
            sys.exit(1)

        # Split by separator
        clippings = content.split(KindleClippingsParser.SEPARATOR)

        # Parse each clipping
        books_dict: Dict[Tuple[str, str], List[Highlight]] = {}

        for clipping in clippings:
            clipping = clipping.strip()
            if not clipping:
                continue

            parsed = KindleClippingsParser._parse_clipping(clipping)
            if parsed:
                title, author, highlight = parsed
                key = (title, author)

                if key not in books_dict:
                    books_dict[key] = []

                # Only add if not duplicate
                if highlight not in books_dict[key]:
                    books_dict[key].append(highlight)

        # Convert to Book objects
        books = [
            Book(title=title, author=author, highlights=highlights)
            for (title, author), highlights in books_dict.items()
        ]

        return books

    @staticmethod
    def _parse_clipping(clipping: str) -> Optional[Tuple[str, str, Highlight]]:
        """Parse a single clipping entry"""
        lines = clipping.split('\n')

        if len(lines) < 3:
            return None

        # First line: "Title (Author)"
        title_line = lines[0].strip()
        title, author = KindleClippingsParser._parse_title_author(title_line)

        if not title:
            return None

        # Second line: metadata with location and possibly page
        metadata_line = lines[1].strip()
        location = KindleClippingsParser._extract_location(metadata_line)
        page = KindleClippingsParser._extract_page(metadata_line)

        if location is None:
            return None

        # Third line onwards: the actual highlight text
        highlight_text = '\n'.join(lines[2:]).strip()

        if not highlight_text:
            return None

        # Sanitize the highlight text before creating the Highlight object
        highlight_text = KindleClippingsParser.sanitize_text(highlight_text)

        highlight = Highlight(text=highlight_text, location=location, page=page)
        return title, author, highlight

    @staticmethod
    def _parse_title_author(line: str) -> Tuple[str, str]:
        """Extract title and author from the first line"""
        # Format: "Title (Author)" or "Title"
        match = re.match(r'^(.+?)\s*\(([^)]+)\)\s*$', line)

        if match:
            title = match.group(1).strip()
            author = match.group(2).strip()
        else:
            # No author in parentheses
            title = line.strip()
            author = "Unknown"

        # Sanitize title and author
        title = KindleClippingsParser.sanitize_text(title)
        author = KindleClippingsParser.sanitize_text(author)

        return title, author

    @staticmethod
    def _extract_location(line: str) -> Optional[int]:
        """Extract location number from metadata line"""
        # Look for patterns like "Location 375" or "location 375-376"
        match = re.search(r'[Ll]ocation\s+(\d+)', line)

        if match:
            return int(match.group(1))

        return None

    @staticmethod
    def _extract_page(line: str) -> Optional[int]:
        """Extract page number from metadata line"""
        # Look for patterns like "page 15" or "Page 42"
        match = re.search(r'[Pp]age\s+(\d+)', line)

        if match:
            return int(match.group(1))

        return None


class NotionBookmarksManager:
    """Manages Notion database operations for bookmarks"""

    AUTHOR_MATCH_THRESHOLD = 80  # Fuzzy match threshold for authors

    # Safe emojis that work well in Notion
    SAFE_EMOJIS = [
        '📚', '📖', '📕', '📗', '📘', '📙', '📔', '📓', '📒', '📝',
        '✨', '🌟', '⭐', '💡', '🔖', '📌', '🎯', '🎨', '🎭', '🎪',
        '🌈', '🌸', '🌺', '🌻', '🌼', '🌷', '🏆', '🎁', '🎀', '🎊'
    ]

    def __init__(self, api_token: str, database_id: str):
        """Initialize Notion client"""
        self.client = Client(auth=api_token)
        self.database_id = database_id
        self.stats = {
            'books_added': 0,
            'books_updated': 0,
            'highlights_added': 0,
            'errors': [],
            'books_added_list': [],
            'books_updated_list': []
        }

    def _get_safe_emoji(self) -> str:
        """Get a random safe emoji that works in Notion"""
        return random.choice(self.SAFE_EMOJIS)

    def process_books(self, books: List[Book]) -> None:
        """Process all books and add/update them in Notion"""
        print(f"\n📚 Processing {len(books)} books...\n")

        for book in books:
            try:
                self._process_book(book)
            except Exception as e:
                error_msg = f"Error processing '{book.title}' by {book.author}: {str(e)}"
                print(f"⚠️  {error_msg}")
                self.stats['errors'].append(error_msg)

        self._print_summary()

    def _process_book(self, book: Book) -> None:
        """Process a single book"""
        print(f"📖 Processing: {book.title} by {book.author}")

        # Fetch metadata if not already present
        if book.metadata is None:
            print(f"   🔍 Fetching book metadata...")
            book.metadata = BookMetadataFetcher.fetch_metadata(book.title, book.author)

        # Check if book already exists
        existing_page = self._find_existing_book(book.title, book.author)

        if existing_page:
            # Update existing page
            print(f"   ↪ Found existing page, checking for new highlights...")
            new_highlights = self._get_new_highlights(existing_page['id'], book.highlights)

            if new_highlights:
                self._append_highlights(existing_page['id'], new_highlights)
                self._update_bookmark_count(existing_page['id'], existing_page, len(new_highlights))
                self.stats['books_updated'] += 1
                self.stats['books_updated_list'].append({
                    'title': book.title,
                    'author': book.author,
                    'new_highlights': len(new_highlights)
                })
                self.stats['highlights_added'] += len(new_highlights)
                print(f"   ✅ Added {len(new_highlights)} new highlight(s)")
            else:
                print(f"   ℹ️  No new highlights to add")
        else:
            # Create new page
            self._create_book_page(book)
            self.stats['books_added'] += 1
            self.stats['books_added_list'].append({
                'title': book.title,
                'author': book.author,
                'highlights': len(book.highlights)
            })
            self.stats['highlights_added'] += len(book.highlights)
            print(f"   ✅ Created new page with {len(book.highlights)} highlight(s)")

    def _find_existing_book(self, title: str, author: str) -> Optional[Dict]:
        """Find existing book page in database using fuzzy matching"""
        try:
            # Query the data source (Notion 2025 API)
            results = self.client.data_sources.query(data_source_id=self.database_id)

            # Clean the title for comparison (remove BOM and whitespace)
            clean_title = title.strip().lstrip('\ufeff').lower()

            for page in results['results']:
                properties = page['properties']

                # Get title
                page_title = ""
                if 'Title' in properties and properties['Title']['title']:
                    page_title = properties['Title']['title'][0]['plain_text']

                # Get author
                page_author = ""
                if 'Authors' in properties:
                    if properties['Authors']['rich_text']:
                        page_author = properties['Authors']['rich_text'][0]['plain_text']

                # Clean the page title for comparison
                clean_page_title = page_title.strip().lstrip('\ufeff').lower()

                # Check if title matches exactly
                if clean_page_title == clean_title:
                    # Check if author matches with fuzzy matching
                    author_similarity = fuzz.ratio(
                        page_author.strip().lower(),
                        author.strip().lower()
                    )

                    if author_similarity >= self.AUTHOR_MATCH_THRESHOLD:
                        return page

            return None

        except APIResponseError as e:
            print(f"   ⚠️  Error querying database: {e}")
            return None

    def _get_new_highlights(self, page_id: str, highlights: List[Highlight]) -> List[Highlight]:
        """Get highlights that don't already exist in the page"""
        try:
            # Get existing page content
            blocks = self.client.blocks.children.list(block_id=page_id)

            # Extract existing highlight texts
            existing_texts = set()
            for block in blocks['results']:
                if block['type'] == 'paragraph':
                    paragraph = block['paragraph']
                    if paragraph['rich_text']:
                        # Extract just the highlight text (without emoji and reference)
                        full_text = ''.join([t['plain_text'] for t in paragraph['rich_text']])
                        # Remove the paperclip emoji and reference (page or location)
                        text = re.sub(r'^📎\s*', '', full_text)
                        # Remove both page references (📖15) and location references (📖loc 150)
                        text = re.sub(r'\s*\(📖(?:loc\s+)?\d+\)\s*$', '', text)
                        existing_texts.add(text.strip())

            # Filter out highlights that already exist
            new_highlights = [
                h for h in highlights
                if h.text.strip() not in existing_texts
            ]

            return new_highlights

        except APIResponseError as e:
            print(f"   ⚠️  Error reading page content: {e}")
            # If we can't read the page, assume all highlights are new
            return highlights

    def _append_highlights(self, page_id: str, highlights: List[Highlight]) -> None:
        """Append new highlights to an existing page"""
        blocks_to_add = []
        for i, highlight in enumerate(highlights):
            # Add blank line before the new highlight (to separate from existing content)
            if i == 0:
                blocks_to_add.append({
                    'object': 'block',
                    'type': 'paragraph',
                    'paragraph': {'rich_text': []}
                })

            blocks_to_add.append(self._create_highlight_block(highlight))

            # Add blank line between highlights (but not after the last one)
            if i < len(highlights) - 1:
                blocks_to_add.append({
                    'object': 'block',
                    'type': 'paragraph',
                    'paragraph': {'rich_text': []}
                })

        try:
            # Send highlights in batches of 100 blocks
            batch_size = 100
            for i in range(0, len(blocks_to_add), batch_size):
                batch = blocks_to_add[i:i + batch_size]
                self.client.blocks.children.append(block_id=page_id, children=batch)
        except APIResponseError as e:
            raise Exception(f"Failed to append highlight: {e}")

    def _update_bookmark_count(self, page_id: str, page: Dict, additional_count: int) -> None:
        """Update the Bookmarks count property"""
        try:
            # Get current count
            current_count = 0
            if 'Bookmarks' in page['properties']:
                bookmarks_prop = page['properties']['Bookmarks']
                if bookmarks_prop['type'] == 'number' and bookmarks_prop['number'] is not None:
                    current_count = bookmarks_prop['number']

            new_count = current_count + additional_count

            self.client.pages.update(
                page_id=page_id,
                properties={
                    'Bookmarks': {'number': new_count}
                }
            )
        except APIResponseError as e:
            print(f"   ⚠️  Failed to update bookmark count: {e}")

    def _create_book_page(self, book: Book) -> None:
        """Create a new book page in the database"""
        try:
            # Sanitize title and author before sending to Notion
            sanitized_title = KindleClippingsParser.sanitize_text(book.title).lstrip('\ufeff')
            sanitized_author = KindleClippingsParser.sanitize_text(book.author).lstrip('\ufeff')

            # Debug logging
            print(f"   📄 Creating page with title length: {len(sanitized_title)}, author length: {len(sanitized_author)}")

            # Prepare properties
            properties = {
                'Title': {
                    'title': [{'text': {'content': sanitized_title}}]
                },
                'Authors': {
                    'rich_text': [{'text': {'content': sanitized_author}}]
                },
                'Bookmarks': {
                    'number': len(book.highlights)
                }
            }

            # Add category if we have it - fix commas issue
            if book.metadata and book.metadata.categories:
                # Remove commas from category names and split on commas
                category_names = []
                for cat in book.metadata.categories[:3]:  # Max 3 categories
                    # Split on commas and take individual parts
                    parts = [p.strip() for p in cat.split(',')]
                    for part in parts[:2]:  # Max 2 parts per original category
                        if part and part not in [c['name'] for c in category_names]:
                            category_names.append({'name': part})
                properties['Category'] = {'multi_select': category_names[:3]}
            else:
                properties['Category'] = {'multi_select': [{'name': 'Unknown'}]}

            # Add description if we have it
            if book.metadata and book.metadata.description:
                sanitized_description = KindleClippingsParser.sanitize_text(book.metadata.description)
                properties['Description'] = {
                    'rich_text': [{'text': {'content': sanitized_description}}]
                }

            # Prepare icon (random emoji) - use safe emoji
            icon = {'type': 'emoji', 'emoji': self._get_safe_emoji()}

            # Prepare cover (if available)
            cover = None
            if book.metadata and book.metadata.cover_url:
                cover = {'type': 'external', 'external': {'url': book.metadata.cover_url}}

            # Create the page with properties (Notion 2025 API uses data_source_id)
            page_data = {
                'parent': {'data_source_id': self.database_id},
                'properties': properties,
                'icon': icon
            }

            if cover:
                page_data['cover'] = cover

            page = self.client.pages.create(**page_data)

            # Add highlights as content blocks with blank lines between
            # Notion has a limit of 100 blocks per request, so we need to batch
            highlight_blocks = []
            for i, h in enumerate(book.highlights):
                highlight_blocks.append(self._create_highlight_block(h))
                # Add blank paragraph between highlights (but not after the last one)
                if i < len(book.highlights) - 1:
                    highlight_blocks.append({
                        'object': 'block',
                        'type': 'paragraph',
                        'paragraph': {'rich_text': []}
                    })

            # Send highlights in batches of 100 blocks
            if highlight_blocks:
                batch_size = 100
                for i in range(0, len(highlight_blocks), batch_size):
                    batch = highlight_blocks[i:i + batch_size]
                    self.client.blocks.children.append(
                        block_id=page['id'],
                        children=batch
                    )

        except APIResponseError as e:
            raise Exception(f"Failed to create page: {e}")

    def _create_highlight_block(self, highlight: Highlight) -> Dict:
        """Create a Notion block for a highlight with proper formatting"""
        # Sanitize the highlight text before sending to Notion
        sanitized_text = KindleClippingsParser.sanitize_text(highlight.text)

        # Debug logging
        page_info = f"page {highlight.page}, " if highlight.page else ""
        print(f"   📝 Creating highlight block ({page_info}location {highlight.location}, length: {len(sanitized_text)} chars)")

        # Double-check for any remaining surrogate characters
        for i, char in enumerate(sanitized_text):
            code_point = ord(char)
            if 0xD800 <= code_point <= 0xDFFF:
                print(f"   ⚠️  WARNING: Found surrogate at position {i} (U+{code_point:04X}) in highlight at location {highlight.location}")
                # Remove it
                sanitized_text = sanitized_text[:i] + sanitized_text[i+1:]

        # Notion has a limit of 2000 characters per text block
        # Account for the emoji, space, and reference
        # Use page number if available, otherwise use location
        if highlight.page:
            reference_text = f'(📖{highlight.page})'
        else:
            reference_text = f'(📖loc {highlight.location})'

        prefix = '📎 '
        max_highlight_length = 2000 - len(prefix) - len(reference_text) - 5  # 5 char buffer

        if len(sanitized_text) > max_highlight_length:
            sanitized_text = sanitized_text[:max_highlight_length] + '...'
            print(f"   ⚠️  Truncated highlight to {max_highlight_length} characters")

        return {
            'object': 'block',
            'type': 'paragraph',
            'paragraph': {
                'rich_text': [
                    {
                        'type': 'text',
                        'text': {'content': f'{prefix}{sanitized_text} '}
                    },
                    {
                        'type': 'text',
                        'text': {'content': reference_text},
                        'annotations': {
                            'bold': True,
                            'color': 'yellow'
                        }
                    }
                ]
            }
        }

    def _print_summary(self) -> None:
        """Print summary of operations"""
        print("\n" + "="*60)
        print("📊 SUMMARY")
        print("="*60)
        print(f"✅ New books added: {self.stats['books_added']}")
        print(f"🔄 Existing books updated: {self.stats['books_updated']}")
        print(f"📎 Total new highlights added: {self.stats['highlights_added']}")

        if self.stats['errors']:
            print(f"\n⚠️  Errors encountered: {len(self.stats['errors'])}")
            for error in self.stats['errors']:
                print(f"   • {error}")
        else:
            print("\n🎉 No errors!")

        print("="*60 + "\n")


def main():
    """Main entry point"""
    print("\n" + "="*60)
    print("📚 Kindle to Notion Highlights Importer")
    print("="*60 + "\n")

    # Get inputs from user
    notion_token = input("Enter your Notion API token: ").strip()
    if not notion_token:
        print("❌ Error: Notion API token is required")
        sys.exit(1)

    database_id = input("Enter your Notion database ID: ").strip()
    if not database_id:
        print("❌ Error: Database ID is required")
        sys.exit(1)

    clippings_path = input("Enter the path to your clippings.txt file: ").strip()
    if not clippings_path:
        print("❌ Error: File path is required")
        sys.exit(1)

    # Parse clippings file
    print(f"\n📖 Parsing clippings file: {clippings_path}")
    books = KindleClippingsParser.parse_file(clippings_path)
    print(f"✅ Found {len(books)} book(s) with highlights")

    # Process books in Notion
    manager = NotionBookmarksManager(notion_token, database_id)
    manager.process_books(books)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)
