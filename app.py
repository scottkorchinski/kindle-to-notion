#!/usr/bin/env python3
"""
Web interface for Kindle to Notion Highlights Importer
"""

import os
from flask import Flask, render_template, request, jsonify, session
from werkzeug.utils import secure_filename
from kindle_to_notion import KindleClippingsParser, NotionBookmarksManager

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


@app.route('/')
def index():
    """Render the main page"""
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    """Handle file upload and parse clippings"""
    try:
        # Check if file is in request
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400

        file = request.files['file']

        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Save file
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        # Parse the file
        books = KindleClippingsParser.parse_file(filepath)

        # Store books in session for later use
        session['books_data'] = [
            {
                'title': book.title,
                'author': book.author,
                'highlight_count': len(book.highlights)
            }
            for book in books
        ]
        session['filepath'] = filepath

        # Clean up file after parsing
        # Note: We're keeping it for now in case user wants to re-sync

        return jsonify({
            'success': True,
            'book_count': len(books),
            'books': session['books_data']
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/sync', methods=['POST'])
def sync_to_notion():
    """Sync parsed books to Notion"""
    try:
        data = request.get_json()

        notion_token = data.get('notion_token', '').strip()
        database_id = data.get('database_id', '').strip()

        if not notion_token:
            return jsonify({'error': 'Notion API token is required'}), 400

        if not database_id:
            return jsonify({'error': 'Database ID is required'}), 400

        if 'filepath' not in session:
            return jsonify({'error': 'No file uploaded. Please upload a file first.'}), 400

        # Re-parse the file (in case we need fresh data)
        filepath = session['filepath']
        books = KindleClippingsParser.parse_file(filepath)

        # Process books in Notion
        manager = NotionBookmarksManager(notion_token, database_id)
        manager.process_books(books)

        # Clean up uploaded file
        try:
            os.remove(filepath)
        except:
            pass

        # Clear session
        session.pop('books_data', None)
        session.pop('filepath', None)

        return jsonify({
            'success': True,
            'stats': {
                'books_added': manager.stats['books_added'],
                'books_updated': manager.stats['books_updated'],
                'highlights_added': manager.stats['highlights_added'],
                'errors': manager.stats['errors'],
                'books_added_list': manager.stats['books_added_list'],
                'books_updated_list': manager.stats['books_updated_list']
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    print("\n" + "="*60)
    print("📚 Kindle to Notion - Web Interface")
    print("="*60)
    print("\n🌐 Starting server at http://localhost:8080")
    print("   Press Ctrl+C to stop\n")

    app.run(debug=True, host='0.0.0.0', port=8080)
