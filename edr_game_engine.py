#!/usr/bin/env python3
"""
EDR Adversarial Game Engine
Controls libvirt VMs, injects payloads, monitors EDR, resets clones
"""
import json
import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Tuple
import libvirt
import xml.etree.ElementTree as ET

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

class EDRGameEngine:
    def __init__(self, session_dir: Path, edr_type: str = "sentinelone"):
        self.session_dir = Path(session_dir)
        self.edr_type = edr_type
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.conn = None
        self.metrics = {
            "total_rounds": 0,
            "detected": 0,
            "escaped": 0,
            "escapes": []
        }

    def connect(self) -> None:
        try:
            self.conn = libvirt.open('qemu:///system')
            logger.info("Connected to libvirt")
        except libvirt.libvirtError as e:
            logger.error(f"Failed to connect to libvirt: {e}")
            raise

    def disconnect(self) -> None:
        if self.conn:
            self.conn.close()

    def get_clone(self, clone_id: int) -> Optional[object]:
        """Get a clone domain by ID"""
        try:
            domain_name = f"clone-{clone_id}"
            return self.conn.lookupByName(domain_name)
        except libvirt.libvirtError:
            return None

    def create_clone_from_snapshot(self, base_image: Path, clone_id: int, snapshot_name: str = "base") -> bool:
        """Create a clone from a base snapshot"""
        try:
            clone_name = f"clone-{clone_id}"
            clone_image = self.session_dir / f"{clone_name}.qcow2"

            # Create COW layer from base
            subprocess.run([
                "qemu-img", "create", "-f", "qcow2",
                "-b", str(base_image),
                str(clone_image)
            ], check=True, capture_output=True)

            logger.info(f"Created clone image: {clone_image}")

            # Create VM XML
            vm_xml = f"""
<domain type='kvm'>
  <name>{clone_name}</name>
  <memory unit='GiB'>8</memory>
  <vcpu>4</vcpu>
  <os>
    <type arch='x86_64'>hvm</type>
  </os>
  <devices>
    <disk type='file' device='disk'>
      <driver name='qemu' type='qcow2'/>
      <source file='{clone_image}'/>
      <target dev='vda' bus='virtio'/>
    </disk>
    <interface type='network'>
      <source network='default'/>
      <model type='virtio'/>
    </interface>
    <console type='pty'>
      <target type='serial' port='0'/>
    </console>
  </devices>
</domain>
"""
            # Define and start VM
            self.conn.defineXML(vm_xml)
            dom = self.conn.lookupByName(clone_name)
            dom.create()
            logger.info(f"Started clone: {clone_name}")
            return True

        except Exception as e:
            logger.error(f"Failed to create clone: {e}")
            return False

    def inject_payload(self, clone_id: int, payload_path: Path, technique: str = "unknown") -> bool:
        """Inject payload into running clone via QEMU guest agent or SSH"""
        try:
            domain = self.get_clone(clone_id)
            if not domain:
                logger.error(f"Clone {clone_id} not found")
                return False

            if domain.isActive() == 0:
                logger.warning(f"Clone {clone_id} not running")
                return False

            # Copy payload to clone (simplified - assumes SSH available)
            clone_ip = self._get_clone_ip(clone_id)
            if not clone_ip:
                logger.error(f"Could not get IP for clone {clone_id}")
                return False

            # SCP the payload
            subprocess.run([
                "scp", "-o", "StrictHostKeyChecking=no",
                str(payload_path),
                f"root@{clone_ip}:/tmp/payload.exe"
            ], check=True, capture_output=True, timeout=30)

            # Execute via SSH with timeout
            result = subprocess.run([
                "ssh", "-o", "StrictHostKeyChecking=no",
                f"root@{clone_ip}",
                "/tmp/payload.exe"
            ], capture_output=True, timeout=15)

            logger.info(f"Executed payload on clone {clone_id} (technique: {technique})")
            return True

        except subprocess.TimeoutExpired:
            logger.info(f"Payload execution timeout on clone {clone_id} - likely blocked by EDR")
            return False
        except Exception as e:
            logger.error(f"Payload injection failed: {e}")
            return False

    def check_edr_detection(self, clone_id: int) -> Tuple[bool, str]:
        """Check if EDR detected the payload on clone"""
        try:
            domain = self.get_clone(clone_id)
            if not domain or domain.isActive() == 0:
                return True, "VM crashed or stopped"

            clone_ip = self._get_clone_ip(clone_id)
            if not clone_ip:
                return False, "No IP"

            # Check EDR logs via SSH
            if self.edr_type == "sentinelone":
                # S1 stores logs in Windows Event Log + local files
                result = subprocess.run([
                    "ssh", "-o", "StrictHostKeyChecking=no",
                    f"root@{clone_ip}",
                    "powershell", "-Command",
                    "Get-EventLog -LogName 'Application' -Source 'SentinelOne' -Newest 5 2>/dev/null | Select-Object Message"
                ], capture_output=True, timeout=10, text=True)

                if "threat" in result.stdout.lower() or "malware" in result.stdout.lower():
                    return True, result.stdout[:200]

            # Generic check: process still running?
            result = subprocess.run([
                "ssh", "-o", "StrictHostKeyChecking=no",
                f"root@{clone_ip}",
                "tasklist | grep payload.exe"
            ], capture_output=True, timeout=5)

            if result.returncode == 0:
                return False, "Process still running"
            else:
                return True, "Process killed by EDR"

        except Exception as e:
            logger.error(f"Detection check failed: {e}")
            return True, f"Error: {str(e)}"

    def reset_clone(self, clone_id: int) -> bool:
        """Reset clone to base snapshot"""
        try:
            domain = self.get_clone(clone_id)
            if not domain:
                return False

            if domain.isActive():
                domain.destroy()
                time.sleep(2)

            domain.undefine()

            clone_image = self.session_dir / f"clone-{clone_id}.qcow2"
            if clone_image.exists():
                clone_image.unlink()

            logger.info(f"Reset clone {clone_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to reset clone: {e}")
            return False

    def _get_clone_ip(self, clone_id: int) -> Optional[str]:
        """Get IP address of clone VM"""
        try:
            domain = self.get_clone(clone_id)
            if not domain:
                return None

            # Try to get IP from domain info
            tree = ET.fromstring(domain.XMLDesc())
            # Simplified - assumes static IP or DHCP with known range
            return f"192.168.122.{100 + clone_id}"

        except Exception:
            return None

    def save_metrics(self) -> None:
        """Save session metrics to JSON"""
        metrics_file = self.session_dir / "metrics.json"
        with open(metrics_file, "w") as f:
            json.dump(self.metrics, f, indent=2)
        logger.info(f"Saved metrics to {metrics_file}")

    def add_escape_record(self, technique: str, payload: str, technique_id: str = "unknown") -> None:
        """Record a successful evasion"""
        self.metrics["escaped"] += 1
        self.metrics["escapes"].append({
            "timestamp": datetime.now().isoformat(),
            "technique": technique,
            "technique_id": technique_id,
            "payload": payload[:100]
        })
