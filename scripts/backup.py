#!/usr/bin/env python3
"""
Backup utility for eco-policy-agent data.

This script creates backups of:
- Vector database (ChromaDB)
- BM25 indices
- Processed documents
- Configuration files
"""

import sys
import json
import shutil
import tarfile
import hashlib
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any


class BackupManager:
    """Manages backups of eco-policy-agent data."""

    def __init__(self, data_dir: Path = Path("data"), backup_dir: Path = Path("backups")):
        self.data_dir = data_dir
        self.backup_dir = backup_dir
        self.backup_dir.mkdir(exist_ok=True)

        self.metadata_file = self.backup_dir / "backup_manifest.json"
        self.manifest = self._load_manifest()

    def _load_manifest(self) -> Dict[str, Any]:
        """Load backup manifest."""
        if self.metadata_file.exists():
            with open(self.metadata_file, "r") as f:
                return json.load(f)
        return {"backups": []}

    def _save_manifest(self):
        """Save backup manifest."""
        with open(self.metadata_file, "w") as f:
            json.dump(self.manifest, f, indent=2)

    def _calculate_checksum(self, path: Path) -> str:
        """Calculate SHA256 checksum of a file."""
        sha256 = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _get_size(self, path: Path) -> int:
        """Get total size of a directory or file in bytes."""
        if path.is_file():
            return path.stat().st_size
        total = 0
        for item in path.rglob("*"):
            if item.is_file():
                total += item.stat().st_size
        return total

    def create_backup(
        self, name: str | None = None, include_raw: bool = False
    ) -> Dict[str, Any]:
        """Create a backup of all data."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = name or f"backup_{timestamp}"
        backup_path = self.backup_dir / f"{backup_name}.tar.gz"

        print(f"📦 Creating backup: {backup_name}")
        print(f"   Destination: {backup_path}")

        # Collect files to backup
        files_to_backup = [
            self.data_dir / "chroma_db",
            self.data_dir / "processed",
        ]

        if include_raw:
            files_to_backup.append(self.data_dir / "raw")

        # Also backup config
        config_files = [Path(".env"), Path("pyproject.toml")]
        files_to_backup.extend([f for f in config_files if f.exists()])

        # Create tarball
        with tarfile.open(backup_path, "w:gz") as tar:
            for item in files_to_backup:
                if item.exists():
                    print(f"   Adding: {item}")
                    tar.add(item, arcname=item.name)

        # Calculate checksum and size
        checksum = self._calculate_checksum(backup_path)
        size = self._get_size(backup_path)

        backup_info = {
            "name": backup_name,
            "timestamp": datetime.now().isoformat(),
            "file": str(backup_path),
            "size_bytes": size,
            "size_mb": size / (1024 * 1024),
            "checksum": checksum,
            "includes_raw": include_raw,
        }

        # Add to manifest
        self.manifest["backups"].append(backup_info)
        self._save_manifest()

        print(f"✅ Backup created successfully")
        print(f"   Size: {backup_info['size_mb']:.2f} MB")
        print(f"   Checksum: {checksum[:16]}...")

        return backup_info

    def list_backups(self) -> List[Dict[str, Any]]:
        """List all available backups."""
        return self.manifest.get("backups", [])

    def restore_backup(self, backup_name: str, force: bool = False) -> bool:
        """Restore a backup from archive."""
        # Find backup
        backup_info = None
        for backup in self.manifest["backups"]:
            if backup["name"] == backup_name:
                backup_info = backup
                break

        if not backup_info:
            print(f"❌ Backup not found: {backup_name}")
            return False

        backup_path = Path(backup_info["file"])

        if not backup_path.exists():
            print(f"❌ Backup file missing: {backup_path}")
            return False

        # Verify checksum
        current_checksum = self._calculate_checksum(backup_path)
        if current_checksum != backup_info["checksum"]:
            print(f"❌ Backup checksum mismatch!")
            print(f"   Expected: {backup_info['checksum']}")
            print(f"   Got: {current_checksum}")
            return False

        print(f"📦 Restoring backup: {backup_name}")

        if not force:
            response = input("This will overwrite existing data. Continue? (yes/no): ")
            if response.lower() not in ["yes", "y"]:
                print("Restore cancelled.")
                return False

        # Extract backup
        with tarfile.open(backup_path, "r:gz") as tar:
            tar.extractall(self.data_dir.parent)

        print(f"✅ Backup restored successfully")
        return True

    def delete_backup(self, backup_name: str) -> bool:
        """Delete a backup."""
        # Find backup
        backup_info = None
        for i, backup in enumerate(self.manifest["backups"]):
            if backup["name"] == backup_name:
                backup_info = backup
                break

        if not backup_info:
            print(f"❌ Backup not found: {backup_name}")
            return False

        backup_path = Path(backup_info["file"])

        # Delete file
        if backup_path.exists():
            backup_path.unlink()

        # Remove from manifest
        self.manifest["backups"].remove(backup_info)
        self._save_manifest()

        print(f"✅ Backup deleted: {backup_name}")
        return True

    def cleanup_old_backups(self, keep: int = 5) -> List[str]:
        """Remove old backups, keeping only the most recent N."""
        backups = sorted(
            self.manifest["backups"],
            key=lambda b: b["timestamp"],
            reverse=True,
        )

        to_delete = backups[keep:]
        deleted_names = []

        for backup in to_delete:
            if self.delete_backup(backup["name"]):
                deleted_names.append(backup["name"])

        if deleted_names:
            print(f"🗑️  Deleted {len(deleted_names)} old backup(s)")

        return deleted_names


def main():
    """Main entry point for CLI."""
    import argparse

    parser = argparse.ArgumentParser(description="Backup and restore eco-policy-agent data")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Create backup
    create_parser = subparsers.add_parser("create", help="Create a backup")
    create_parser.add_argument("--name", help="Backup name")
    create_parser.add_argument("--include-raw", action="store_true", help="Include raw documents")

    # List backups
    subparsers.add_parser("list", help="List all backups")

    # Restore backup
    restore_parser = subparsers.add_parser("restore", help="Restore a backup")
    restore_parser.add_argument("name", help="Backup name to restore")
    restore_parser.add_argument("--force", action="store_true", help="Skip confirmation")

    # Delete backup
    delete_parser = subparsers.add_parser("delete", help="Delete a backup")
    delete_parser.add_argument("name", help="Backup name to delete")

    # Cleanup
    cleanup_parser = subparsers.add_parser("cleanup", help="Remove old backups")
    cleanup_parser.add_argument("--keep", type=int, default=5, help="Number of backups to keep")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    manager = BackupManager()

    if args.command == "create":
        manager.create_backup(name=args.name, include_raw=args.include_raw)
    elif args.command == "list":
        backups = manager.list_backups()
        if not backups:
            print("No backups found")
        else:
            print(f"Found {len(backups)} backup(s):\n")
            for backup in backups:
                print(f"  📦 {backup['name']}")
                print(f"     Date: {backup['timestamp']}")
                print(f"     Size: {backup['size_mb']:.2f} MB")
                print()
    elif args.command == "restore":
        manager.restore_backup(args.name, force=args.force)
    elif args.command == "delete":
        manager.delete_backup(args.name)
    elif args.command == "cleanup":
        manager.cleanup_old_backups(keep=args.keep)

    return 0


if __name__ == "__main__":
    sys.exit(main())
