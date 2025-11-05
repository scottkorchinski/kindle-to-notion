# 📚 Kindle to Notion Highlights Importer

Import your Kindle highlights into Notion with a beautiful web interface! Features automatic deduplication, smart formatting, and page number extraction.

## Features

- 🌐 **Easy-to-use web interface** - No terminal or command line needed!
- 📖 Parses Kindle `clippings.txt` format automatically
- 📄 **Shows page numbers** when available (with location fallback)
- 🔍 Fuzzy matching to prevent duplicate books (handles author name variations)
- ✨ Smart highlight deduplication (only adds new highlights)
- 📎 Beautiful formatting with paperclip emoji and page references
- 🎨 Bold, yellow-colored page tags: **(📖15)**
- 📊 Detailed summary showing which books were added/updated
- 🔄 Handles large books with 100+ highlights automatically

## Quick Start (Easy Way)

### 1. Install Dependencies (One Time Only)

Open Terminal and run:

```bash
cd ~/Repos/kindle-to-notion
pip install -r requirements.txt
```

### 2. Start the Web Interface

**Option A: Double-click launcher (Easiest!)**
- Find `start.command` in the `kindle-to-notion` folder
- Double-click it to start the server
- Your browser will open automatically at http://localhost:8080

**Option B: Using Terminal**
```bash
cd ~/Repos/kindle-to-notion
python3 app.py
```
Then open http://localhost:8080 in your browser

### 3. Using the Web Interface

1. Upload your `My Clippings.txt` file (drag & drop or click to browse)
2. Review the books that were found
3. Enter your Notion API token and Database ID (see setup below)
4. Click "Sync to Notion"
5. View the detailed results showing which books were added/updated!

## Notion Setup

### Get Your Notion API Token

1. Go to [https://www.notion.so/my-integrations](https://www.notion.so/my-integrations)
2. Click "+ New integration"
3. Give it a name (e.g., "Kindle Importer")
4. Select the workspace where your bookmarks database lives
5. Click "Submit"
6. Copy the "Internal Integration Token" (starts with `secret_`)

### Get Your Database ID

1. Open your "My Bookmarks" database in Notion
2. Click "Share" in the top right
3. Click "Invite" and add your integration
4. Copy the database ID from the URL:
   - URL format: `https://www.notion.so/your-workspace/DATABASE_ID?v=...`
   - The DATABASE_ID is the 32-character string (with dashes)

### Database Properties

Make sure your Notion database has these properties:

- **Title** (Title type) - Required
- **Authors** (Text type) - Required
- **Bookmarks** (Number type) - Required
- **Category** (Multi-select type) - Optional (auto-populated from Google Books)
- **Description** (Text type) - Optional (auto-populated from Google Books)

## Kindle Clippings File

The script expects the standard Kindle clippings format:

```
Book Title (Author Name)
- Your Highlight on page 25 | Location 375-376 | Added on Monday, January 1, 2024 12:00:00 PM

The actual highlight text goes here.
==========
```

### Where to Find Your Clippings

1. **Kindle Device**: Connect via USB, find `documents/My Clippings.txt`
2. **Kindle App**: Export your highlights (varies by platform)

## Output Format

Each highlight is formatted as:

```
📎 This is your highlight text (📖15)
```

Where:
- 📎 = Paperclip emoji at the start
- The highlight text in between
- **(📖15)** = Bold, yellow page number (or location if no page number available)

## How It Works

1. **Parsing**: Reads your clippings.txt and extracts books, authors, and highlights
2. **Matching**: Checks for existing books using fuzzy author matching (handles "Stephen King" vs "King, Stephen")
3. **Deduplication**: Only adds highlights that don't already exist (matches by text content)
4. **Formatting**: Creates beautifully formatted Notion pages with proper emoji and styling
5. **Summary**: Shows you what was added/updated

## Error Handling

- If a book can't be accessed (permissions issue), it's skipped
- Other books continue processing normally
- All errors are logged and shown in the summary

## Example Output

```
📚 Kindle to Notion Highlights Importer
============================================================

Enter your Notion API token: secret_***
Enter your Notion database ID: a1b2c3d4***
Enter the path to your clippings.txt file: clippings.txt

📖 Parsing clippings file: clippings.txt
✅ Found 12 book(s) with highlights

📚 Processing 12 books...

📖 Processing: Atomic Habits by James Clear
   ✅ Created new page with 23 highlight(s)

📖 Processing: Deep Work by Cal Newport
   ↪ Found existing page, checking for new highlights...
   ✅ Added 5 new highlight(s)

============================================================
📊 SUMMARY
============================================================
✅ New books added: 8
🔄 Existing books updated: 4
📎 Total new highlights added: 127

🎉 No errors!
============================================================
```

## Troubleshooting

**"Error: File not found"**
- Check the file path is correct
- Make sure the file is accessible

**"Error querying database"**
- Verify your API token is correct
- Make sure the integration has access to the database
- Check the database ID is correct

**"No highlights being added"**
- Check that the database properties match the required names
- Ensure the integration has write permissions

## License

MIT
