#!/usr/bin/env python3
"""
File System Watcher - Monitors /Inbox folder for new files.

This is the Bronze Tier implementation of a Watcher. It monitors the local
filesystem for new files dropped into the /Inbox folder and creates action
files for the AI Employee to process.

Architecture:
    - Extends BaseWatcher
    - Uses watchtower (cross-platform file watching)
    - Maintains processed files log to avoid duplicates
    - Handles file metadata extraction

Usage:
    python filesystem_watcher.py --vault ./ai_employee_vault

Features:
    - Real-time file detection using inotify/kqueue/FSEvents
    - Duplicate detection via processed_files.log
    - Automatic metadata extraction
    - Safe file copying (never moves original until processed)
"""

import os
import json
import hashlib
from pathlib import Path
from datetime import datetime
from typing import List, Any, Optional, Dict
from dataclasses import dataclass, asdict

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileCreatedEvent, FileMovedEvent
except ImportError:
    raise ImportError(
        "watchdog package required. Install with: pip install watchdog"
    )

from base_watcher import BaseWatcher


@dataclass
class FileItem:
    """Represents a detected file item."""
    source_path: Path
    filename: str
    size_bytes: int
    created_at: str
    modified_at: str
    file_hash: str  # For duplicate detection
    mime_type: str = "application/octet-stream"

    def to_dict(self) -> Dict:
        return {
            'source_path': str(self.source_path),
            'filename': self.filename,
            'size_bytes': self.size_bytes,
            'created_at': self.created_at,
            'modified_at': self.modified_at,
            'file_hash': self.file_hash,
            'mime_type': self.mime_type
        }


class FileSystemEventProcessor(FileSystemEventHandler):
    """
    Handler for filesystem events.

    Queues events for processing by the main watcher loop.
    """

    def __init__(self, watcher: 'FileSystemWatcher'):
        self.watcher = watcher
        self.pending_items: List[FileItem] = []

    def on_created(self, event):
        """Handle file creation events."""
        if event.is_directory:
            return

        file_path = Path(event.src_path)

        # Skip hidden files and temp files
        if file_path.name.startswith('.') or file_path.name.endswith('~'):
            return

        # Skip if already processed
        if self.watcher._is_processed(file_path):
            return

        item = self.watcher._create_file_item(file_path)
        if item:
            self.pending_items.append(item)
            self.watcher.logger.debug(f"Queued new file: {file_path.name}")

    def on_moved(self, event):
        """Handle file move events (e.g., completed downloads)."""
        if event.is_directory:
            return

        if isinstance(event, FileMovedEvent):
            dest_path = Path(event.dest_path)

            # Only process if moved to our inbox
            if self.watcher.inbox in dest_path.parents or self.watcher.inbox == dest_path.parent:
                self.on_created(FileCreatedEvent(event.dest_path))


class FileSystemWatcher(BaseWatcher):
    """
    Watcher that monitors the /Inbox folder for new files.

    This is the simplest and most reliable watcher for Bronze Tier.
    It requires no external APIs or credentials - just filesystem access.

    Features:
        - Real-time monitoring via OS-specific file watching
        - Duplicate detection via file hash
        - Safe file handling (copies, never moves originals)
        - Rich metadata extraction
    """

    # Common MIME types by extension
    MIME_TYPES = {
        '.txt': 'text/plain',
        '.md': 'text/markdown',
        '.pdf': 'application/pdf',
        '.doc': 'application/msword',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.xls': 'application/vnd.ms-excel',
        '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        '.csv': 'text/csv',
        '.json': 'application/json',
        '.xml': 'application/xml',
        '.html': 'text/html',
        '.htm': 'text/html',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.zip': 'application/zip',
    }

    def __init__(
        self,
        vault_path: str,
        check_interval: int = 30,
        use_polling: bool = False
    ):
        """
        Initialize the filesystem watcher.

        Args:
            vault_path: Path to Obsidian vault
            check_interval: Not used in event-based mode, kept for compatibility
            use_polling: Force polling mode (slower but more compatible)
        """
        super().__init__(vault_path, check_interval)

        self.processed_log = self.logs_path / 'processed_files.json'
        self.processed_hashes: set = self._load_processed_hashes()

        self.event_processor = FileSystemEventProcessor(self)
        self.observer: Optional[Observer] = None
        self.use_polling = use_polling

        self.logger.info(
            f"FileSystemWatcher initialized (polling={use_polling})"
        )

    def _load_processed_hashes(self) -> set:
        """Load set of previously processed file hashes."""
        if self.processed_log.exists():
            try:
                with open(self.processed_log, 'r') as f:
                    data = json.load(f)
                    return set(data.get('hashes', []))
            except Exception as e:
                self.logger.warning(f"Could not load processed log: {e}")
        return set()

    def _save_processed_hash(self, file_hash: str) -> None:
        """Record a file hash as processed."""
        self.processed_hashes.add(file_hash)

        # Save to disk (atomic write)
        temp_file = self.processed_log.with_suffix('.tmp')
        try:
            with open(temp_file, 'w') as f:
                json.dump({
                    'hashes': list(self.processed_hashes),
                    'last_updated': datetime.now().isoformat()
                }, f, indent=2)
            temp_file.replace(self.processed_log)
        except Exception as e:
            self.logger.error(f"Failed to save processed log: {e}")
            if temp_file.exists():
                temp_file.unlink()

    def _is_processed(self, file_path: Path) -> bool:
        """Check if file has already been processed."""
        file_hash = self._compute_hash(file_path)
        return file_hash in self.processed_hashes

    def _compute_hash(self, file_path: Path) -> str:
        """Compute MD5 hash of file for duplicate detection."""
        try:
            hash_md5 = hashlib.md5()
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception:
            # Fallback to path + size + mtime
            stat = file_path.stat()
            fallback = f"{file_path}:{stat.st_size}:{stat.st_mtime}"
            return hashlib.md5(fallback.encode()).hexdigest()

    def _get_mime_type(self, file_path: Path) -> str:
        """Determine MIME type from file extension."""
        ext = file_path.suffix.lower()
        return self.MIME_TYPES.get(ext, 'application/octet-stream')

    def _create_file_item(self, file_path: Path) -> Optional[FileItem]:
        """Create a FileItem from a path."""
        try:
            stat = file_path.stat()

            return FileItem(
                source_path=file_path,
                filename=file_path.name,
                size_bytes=stat.st_size,
                created_at=datetime.fromtimestamp(stat.st_ctime).isoformat(),
                modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                file_hash=self._compute_hash(file_path),
                mime_type=self._get_mime_type(file_path)
            )
        except Exception as e:
            self.logger.error(f"Failed to create file item for {file_path}: {e}")
            return None

    def check_for_updates(self) -> List[FileItem]:
        """
        Check for new files.

        In event-based mode, this returns queued items.
        In polling mode, this scans the directory.
        """
        if self.use_polling:
            # Polling mode - scan directory
            items = []
            for file_path in self.inbox.iterdir():
                if file_path.is_file() and not file_path.name.startswith('.'):
                    if not self._is_processed(file_path):
                        item = self._create_file_item(file_path)
                        if item:
                            items.append(item)
            return items
        else:
            # Event-based mode - return queued items
            items = self.event_processor.pending_items.copy()
            self.event_processor.pending_items.clear()
            return items

    def create_action_file(self, item: FileItem) -> Path:
        """
        Create an action file for a detected file.

        Creates a markdown file in Needs_Action with YAML frontmatter
        containing all file metadata.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = self._sanitize_filename(item.filename)
        action_filename = f"FILE_{timestamp}_{safe_name}.md"
        action_path = self.needs_action / action_filename

        # Determine category
        category = self._categorize_file(item)

        # Build content
        content = f"""---
type: file_processing
category: {category}
source_file: {item.filename}
source_path: {item.source_path}
received_at: {datetime.now().isoformat()}
file_hash: {item.file_hash}
status: pending
priority: medium
size_bytes: {item.size_bytes}
mime_type: {item.mime_type}
---

## File Details

- **Original Name**: {item.filename}
- **Location**: /Inbox/{item.filename}
- **Size**: {self._format_size(item.size_bytes)}
- **Type**: {item.mime_type}
- **Detected Category**: {category}
- **Received**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

## Suggested Actions

Based on file type ({category}), suggested next steps:

{self._get_suggested_actions(category)}

## Processing Notes

- [ ] File validated and logged
- [ ] Awaiting AI Employee processing
- [ ] Action to be determined by Claude Code

---

*Auto-generated by FileSystemWatcher v1.0*
*Bronze Tier - AI Employee*
"""

        action_path.write_text(content, encoding='utf-8')

        # Mark as processed
        self._save_processed_hash(item.file_hash)

        self.logger.info(f"Created action file: {action_path.name}")

        # Log to JSON audit log
        self._log_action(item, action_path)

        return action_path

    def _sanitize_filename(self, filename: str) -> str:
        """Create safe filename for action file."""
        # Remove or replace unsafe characters
        safe = "".join(c if c.isalnum() or c in ('-', '_', '.') else '_' for c in filename)
        return safe[:100]  # Limit length

    def _categorize_file(self, item: FileItem) -> str:
        """Categorize file based on MIME type."""
        mime = item.mime_type
        if 'pdf' in mime or 'word' in mime:
            return 'document'
        elif 'spreadsheet' in mime or 'csv' in mime or 'excel' in mime:
            return 'data'
        elif 'image' in mime:
            return 'image'
        elif 'text' in mime or 'markdown' in mime:
            return 'text'
        elif 'json' in mime or 'xml' in mime:
            return 'data'
        else:
            return 'unknown'

    def _format_size(self, size_bytes: int) -> str:
        """Format file size for human reading."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"

    def _get_suggested_actions(self, category: str) -> str:
        """Get suggested actions based on category."""
        actions = {
            'document': """- [ ] Extract key information
- [ ] Summarize content
- [ ] Determine if response needed
- [ ] Archive to appropriate folder""",
            'data': """- [ ] Validate data format
- [ ] Extract key metrics
- [ ] Generate summary report
- [ ] Import to relevant system""",
            'image': """- [ ] Analyze content (if needed)
- [ ] Rename with descriptive name
- [ ] Archive to media folder""",
            'text': """- [ ] Read and summarize
- [ ] Extract action items
- [ ] Route to appropriate workflow""",
            'unknown': """- [ ] Manual review required
- [ ] Determine file purpose
- [ ] Route or archive"""
        }
        return actions.get(category, actions['unknown'])

    def _log_action(self, item: FileItem, action_path: Path) -> None:
        """Log action to JSON audit log."""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'action_type': 'file_detected',
            'watcher': 'FileSystemWatcher',
            'source_file': str(item.source_path),
            'action_file': str(action_path),
            'file_hash': item.file_hash,
            'metadata': item.to_dict()
        }

        log_file = self.logs_path / f"actions_{datetime.now().strftime('%Y%m%d')}.json"

        try:
            if log_file.exists():
                with open(log_file, 'r') as f:
                    logs = json.load(f)
            else:
                logs = []

            logs.append(log_entry)

            with open(log_file, 'w') as f:
                json.dump(logs, f, indent=2)
        except Exception as e:
            self.logger.error(f"Failed to write audit log: {e}")

    def run(self) -> None:
        """
        Start the filesystem watcher.

        Uses watchtower Observer for efficient file system monitoring.
        Falls back to polling if observer fails to start.
        """
        if not self.use_polling:
            try:
                self.observer = Observer()
                self.observer.schedule(
                    self.event_processor,
                    str(self.inbox),
                    recursive=False
                )
                self.observer.start()
                self.logger.info(f"Started filesystem observer on {self.inbox}")
            except Exception as e:
                self.logger.warning(f"Could not start observer, falling back to polling: {e}")
                self.use_polling = True
                self.observer = None

        # Run the base watcher loop
        try:
            super().run()
        finally:
            if self.observer:
                self.observer.stop()
                self.observer.join()

    def shutdown(self) -> None:
        """Clean shutdown."""
        if self.observer:
            self.observer.stop()
            self.observer.join()
        super().shutdown()


def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description='AI Employee File System Watcher (Bronze Tier)'
    )
    parser.add_argument(
        '--vault',
        type=str,
        default='./ai_employee_vault',
        help='Path to Obsidian vault (default: ./ai_employee_vault)'
    )
    parser.add_argument(
        '--interval',
        type=int,
        default=30,
        help='Check interval in seconds (default: 30)'
    )
    parser.add_argument(
        '--polling',
        action='store_true',
        help='Use polling mode instead of event-based watching'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )

    args = parser.parse_args()

    # Resolve vault path
    vault_path = Path(args.vault).resolve()

    if not vault_path.exists():
        print(f"Error: Vault path does not exist: {vault_path}")
        print("Run this from the directory containing ai_employee_vault, or specify --vault")
        return 1

    print(f"🚀 Starting AI Employee File System Watcher")
    print(f"   Vault: {vault_path}")
    print(f"   Mode: {'Polling' if args.polling else 'Event-based'}")
    print(f"   Interval: {args.interval}s")
    print(f"   Press Ctrl+C to stop\n")

    # Create and run watcher
    watcher = FileSystemWatcher(
        vault_path=str(vault_path),
        check_interval=args.interval,
        use_polling=args.polling
    )

    if args.verbose:
        watcher.logger.setLevel('DEBUG')

    try:
        watcher.run()
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")

    return 0


if __name__ == '__main__':
    exit(main())
