#!/usr/bin/env python3
"""
EDR Log Extractor
Extracts logs from isolated VM images via virsh, SMB, or QCOW2 mount
"""
import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Dict, List
import re

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

class EDRLogExtractor:
    def __init__(self, clone_id: int, clone_ip: str, edr_type: str = "sentinelone"):
        self.clone_id = clone_id
        self.clone_ip = clone_ip
        self.edr_type = edr_type.lower()
        self.logs = []

    def extract_via_ssh(self) -> Dict[str, str]:
        """Extract logs via SSH"""
        logs = {}

        if self.edr_type == "sentinelone":
            # S1 stores logs in multiple locations
            paths = {
                "event_log": "powershell -Command \"Get-EventLog -LogName Application -Source SentinelOne -Newest 100 2>/dev/null | ConvertTo-Json\"",
                "s1_log": "type 'C:\\ProgramData\\SentinelOne\\agent_data\\logs\\*.log'",
                "threat_log": "powershell -Command \"Get-EventLog -LogName Security -Newest 50 2>/dev/null | Select-Object Message\"",
            }
        elif self.edr_type == "crowdstrike":
            # CrowdStrike stores logs in Event Viewer + Windows Logs
            paths = {
                "event_log": "powershell -Command \"Get-EventLog -LogName System -Source CrowdStrike -Newest 100 2>/dev/null | ConvertTo-Json\"",
                "cs_log": "type 'C:\\Program Files\\CrowdStrike\\logs\\*.log'",
            }
        else:
            # Generic paths
            paths = {
                "event_log": "powershell -Command \"Get-EventLog -LogName Application -Newest 100 2>/dev/null\"",
            }

        for log_type, cmd in paths.items():
            try:
                result = subprocess.run([
                    "ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=10",
                    f"root@{self.clone_ip}",
                    cmd
                ], capture_output=True, timeout=20, text=True)

                if result.returncode == 0:
                    logs[log_type] = result.stdout
                    logger.info(f"Extracted {log_type} from clone {self.clone_id}")
                else:
                    logs[log_type] = f"Error: {result.stderr[:200]}"

            except subprocess.TimeoutExpired:
                logs[log_type] = "Timeout"
            except Exception as e:
                logs[log_type] = f"Exception: {str(e)}"

        return logs

    def extract_via_virsh_mount(self, clone_image_path: Path) -> Dict[str, str]:
        """Extract logs by mounting QCOW2 directly"""
        logs = {}

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                # Mount QCOW2
                subprocess.run([
                    "modprobe", "nbd", "max_part=8"
                ], check=False, capture_output=True)

                subprocess.run([
                    "qemu-nbd", "--connect=/dev/nbd0", str(clone_image_path)
                ], check=True, capture_output=True)

                # Find partition
                result = subprocess.run([
                    "fdisk", "-l", "/dev/nbd0"
                ], capture_output=True, text=True)

                # Mount Windows C: drive (usually /dev/nbd0p2)
                mount_point = Path(tmpdir) / "mount"
                mount_point.mkdir(exist_ok=True)

                subprocess.run([
                    "mount", "-o", "ro", "/dev/nbd0p2", str(mount_point)
                ], check=False, capture_output=True)

                # Extract logs
                if self.edr_type == "sentinelone":
                    log_paths = [
                        "ProgramData/SentinelOne/agent_data/logs/",
                        "Windows/System32/winevt/Logs/Application.evtx"
                    ]
                elif self.edr_type == "crowdstrike":
                    log_paths = [
                        "Program Files/CrowdStrike/logs/",
                        "Windows/System32/winevt/Logs/System.evtx"
                    ]
                else:
                    log_paths = ["Windows/System32/winevt/Logs/"]

                for log_path in log_paths:
                    full_path = mount_point / log_path
                    if full_path.exists():
                        try:
                            if full_path.is_dir():
                                result = subprocess.run([
                                    "find", str(full_path), "-type", "f", "-name", "*.log"
                                ], capture_output=True, text=True)
                                logs[log_path] = result.stdout
                            else:
                                # Copy evtx file for analysis
                                logs[log_path] = f"Found: {full_path}"
                        except Exception as e:
                            logs[log_path] = f"Error: {str(e)}"

                # Unmount
                subprocess.run([
                    "umount", str(mount_point)
                ], check=False, capture_output=True)

                subprocess.run([
                    "qemu-nbd", "--disconnect", "/dev/nbd0"
                ], check=False, capture_output=True)

        except Exception as e:
            logger.error(f"Virsh mount extraction failed: {e}")

        return logs

    def extract_via_smb(self) -> Dict[str, str]:
        """Extract logs via SMB share (Windows file sharing)"""
        logs = {}

        try:
            # Mount SMB share (if available)
            with tempfile.TemporaryDirectory() as tmpdir:
                mount_point = Path(tmpdir) / "smb"
                mount_point.mkdir(exist_ok=True)

                subprocess.run([
                    "mount", "-t", "cifs",
                    f"//{self.clone_ip}/c$",
                    str(mount_point),
                    "-o", "username=root,password=,uid=0,gid=0"
                ], check=False, capture_output=True)

                # Extract logs similar to virsh mount
                if (mount_point / "ProgramData/SentinelOne").exists():
                    result = subprocess.run([
                        "find", str(mount_point / "ProgramData/SentinelOne"),
                        "-type", "f", "-name", "*.log"
                    ], capture_output=True, text=True)
                    logs["s1_logs"] = result.stdout

                subprocess.run([
                    "umount", str(mount_point)
                ], check=False, capture_output=True)

        except Exception as e:
            logger.warning(f"SMB extraction not available: {e}")

        return logs

    def parse_logs(self, raw_logs: Dict[str, str]) -> Dict[str, List]:
        """Parse raw logs and extract detections/alerts"""
        parsed = {
            "detections": [],
            "alerts": [],
            "threats": []
        }

        for log_type, content in raw_logs.items():
            if not content or "Error" in content or "Timeout" in content:
                continue

            # Look for threat indicators
            threat_patterns = [
                r"threat|malware|suspicious|detected|quarantine|blocked",
                r"T\d{4}\.?\d{3}|MITRE.*?ATT&CK"
            ]

            for line in content.split("\n"):
                for pattern in threat_patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        parsed["alerts"].append({
                            "log_type": log_type,
                            "message": line[:200]
                        })

            # Parse JSON if available
            try:
                if content.strip().startswith("[") or content.strip().startswith("{"):
                    data = json.loads(content)
                    if isinstance(data, list):
                        parsed["detections"].extend(data[:20])
            except:
                pass

        return parsed

    def save_logs(self, output_dir: Path) -> None:
        """Save extracted logs to files"""
        output_dir.mkdir(parents=True, exist_ok=True)

        ssh_logs = self.extract_via_ssh()
        output_file = output_dir / f"clone-{self.clone_id}-logs.json"

        with open(output_file, "w") as f:
            json.dump(ssh_logs, f, indent=2)

        logger.info(f"Saved logs to {output_file}")
