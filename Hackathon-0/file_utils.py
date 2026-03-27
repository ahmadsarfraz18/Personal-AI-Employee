#!/usr/bin/env python3
"""
File Utilities - Production-safe file operations for AI Employee.

Provides:
- Safe move with overwrite protection (Windows-compatible)
- Atomic file operations
- Structured logging

Usage:
    from file_utils import safe_move_file
    success = safe_move_file(source, destination)
"""

import os
import shutil
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional

logger = logging.getLogger("FileUtils")


def safe_move_file(
    source: Path,
    destination: Path,
    overwrite: bool = False,
) -> bool:
    """
    Safely move a file from source to destination.

    Args:
        source: Source file path
        destination: Destination file path
        overwrite: If True, overwrite existing destination (default: False)

    Returns:
        True if move successful, False otherwise
    """
    if not source.exists():
        logger.error(f"Source file does not exist: {source}")
        return False

    if not source.is_file():
        logger.error(f"Source is not a file: {source}")
        return False

    # Check if destination exists
    if destination.exists():
        if overwrite:
            logger.warning(f"Overwriting existing file: {destination}")
            try:
                destination.unlink()
            except Exception as e:
                logger.error(f"Failed to remove existing file: {e}")
                return False
        else:
            # Generate unique filename with timestamp
            destination = make_unique_filename(destination)
            logger.info(f"Destination exists, using unique name: {destination.name}")

    # Ensure destination parent directory exists
    destination.parent.mkdir(parents=True, exist_ok=True)

    try:
        # Use shutil.move for cross-platform compatibility
        shutil.move(str(source), str(destination))
        logger.info(f"Moved file: {source.name} -> {destination.name}")
        return True

    except PermissionError as e:
        logger.error(f"Permission denied moving file: {e}")
        return False
    except OSError as e:
        # Handle Windows-specific errors like [WinError 183]
        logger.error(f"OS error moving file: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error moving file: {e}")
        return False


def safe_copy_file(
    source: Path,
    destination: Path,
    overwrite: bool = False,
) -> bool:
    """
    Safely copy a file from source to destination.

    Args:
        source: Source file path
        destination: Destination file path
        overwrite: If True, overwrite existing destination (default: False)

    Returns:
        True if copy successful, False otherwise
    """
    if not source.exists():
        logger.error(f"Source file does not exist: {source}")
        return False

    if not source.is_file():
        logger.error(f"Source is not a file: {source}")
        return False

    # Check if destination exists
    if destination.exists():
        if overwrite:
            logger.warning(f"Overwriting existing file: {destination}")
            try:
                destination.unlink()
            except Exception as e:
                logger.error(f"Failed to remove existing file: {e}")
                return False
        else:
            destination = make_unique_filename(destination)
            logger.info(f"Destination exists, using unique name: {destination.name}")

    # Ensure destination parent directory exists
    destination.parent.mkdir(parents=True, exist_ok=True)

    try:
        shutil.copy2(str(source), str(destination))
        logger.info(f"Copied file: {source.name} -> {destination.name}")
        return True

    except PermissionError as e:
        logger.error(f"Permission denied copying file: {e}")
        return False
    except OSError as e:
        logger.error(f"OS error copying file: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error copying file: {e}")
        return False


def make_unique_filename(path: Path) -> Path:
    """
    Generate a unique filename by appending timestamp if file exists.

    Args:
        path: Original file path

    Returns:
        Path with unique filename (e.g., file_20260221_153000.ext)
    """
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    parent = path.parent

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    counter = 1

    while True:
        new_name = f"{stem}_{timestamp}_{counter}{suffix}"
        new_path = parent / new_name
        if not new_path.exists():
            return new_path
        counter += 1
        if counter > 999:
            # Fallback to random
            import random
            random_suffix = random.randint(1000, 9999)
            new_name = f"{stem}_{timestamp}_{random_suffix}{suffix}"
            return parent / new_name


def ensure_directory(path: Path) -> bool:
    """
    Ensure directory exists, create if necessary.

    Args:
        path: Directory path

    Returns:
        True if directory exists or was created
    """
    try:
        path.mkdir(parents=True, exist_ok=True)
        return True
    except Exception as e:
        logger.error(f"Failed to create directory {path}: {e}")
        return False


def safe_delete_file(path: Path) -> bool:
    """
    Safely delete a file.

    Args:
        path: File path to delete

    Returns:
        True if deleted or didn't exist, False on error
    """
    try:
        if path.exists():
            path.unlink()
            logger.info(f"Deleted file: {path.name}")
        return True
    except Exception as e:
        logger.error(f"Failed to delete file {path}: {e}")
        return False
