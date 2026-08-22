# EDR Adversarial Game - Complete Guide

## Overview

The **EDR Adversarial Game** is an automated testing framework that runs **real EDR (Endpoint Detection and Response)** against isolated VM clones to discover detection gaps and evasion techniques.

### How It Works

```
┌─────────────────────────────────────────────────────────┐
│ 1. SETUP                                                 │
│    - Create session config                              │
│    - Spin up 3-5 isolated VM clones from snapshot       │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 2. PLAY (100+ rounds)                                    │
│    - Select clone sequentially                          │
│    - Inject MITRE technique payload (e.g., T1055)       │
│    - Execute & wait 2-3 seconds                         │
│    - Check: Process still running?                      │
│      ✓ YES → ESCAPE +10pts (record technique)           │
│      ✗ NO  → EDR killed it → Reset clone               │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 3. EXTRACT LOGS                                          │
│    - Query EDR logs from each clone (SSH/mount)         │
│    - Parse detections, threats, alerts                  │
│    - Save JSON for analysis                             │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 4. REPORT                                                │
│    - Detection rate (%)                                 │
│    - Evasion rate (%)                                   │
│    - Techniques that ESCAPED → exploit further          │
└─────────────────────────────────────────────────────────┘
```

---

## Prerequisites

### Host System
- **OS**: Linux (Ubuntu 20.04+)
- **KVM/QEMU**: `libvirt` and `libvirt-python` installed
- **Disk**: 100GB+ free (3-5 clones × 30GB each)
- **RAM**: 32GB+ recommended (4GB per clone × 3-5)
- **Network**: Bridged or NAT configured for guest VMs

### Base VM Image
- **Format**: QCOW2 (COW layer friendly)
- **OS**: Windows 10/11 or Windows Server 2019+
- **EDR**: SentinelOne, CrowdStrike, or generic (pre-installed)
- **SSH**: OpenSSH server enabled, root access available
- **Size**: 30GB+ (after install)

---

## Installation

### 1. Install Dependencies

```bash
# Python
pip install libvirt-python

# System packages
sudo apt-get install -y qemu-kvm libvirt-daemon virsh qemu-utils libvirt-python

# Enable/start libvirt
sudo systemctl start libvirtd
sudo usermod -aG libvirt $USER
sudo usermod -aG kvm $USER
# Re-login for group changes to take effect
```

### 2. Clone AngryOxide

```bash
cd ~/AngryOxide
python -m pip install -e .
```

### 3. Prepare Base Image

```bash
# Locate your base QCOW2 image
ls -lh /path/to/base.qcow2

# Verify it boots and EDR is running
# (You can test by starting a single clone manually)
```

---

## Quick Start (3 Steps)

### Step 1: Setup Session

```bash
python edr_game_cli.py setup \
  --session my-game-1 \
  --edr sentinelone \
  --clones 3 \
  --base-image /path/to/base.qcow2
```

Output:
```
[INFO] Creating clone 1...
[INFO] Started clone: clone-1
[INFO] Creating clone 2...
[INFO] Started clone: clone-1
[INFO] Creating clone 3...
[INFO] Started clone: clone-3
[INFO] Setup complete!
```

**What it does:**
- Creates session directory: `~/.edr_game/sessions/my-game-1/`
- Spins up 3 VMs from QCOW2 snapshots
- Each clone gets unique MAC, IP, disk

### Step 2: Play (Run Game)

```bash
python edr_game_cli.py play --session my-game-1 --rounds 100
```

Output (live):
```
Round 1: Clone 1, T1001
  [SSH] Copying payload...
  [SSH] Executing /tmp/payload.exe...
  ✗ ESCAPED: Process still running
  
Round 2: Clone 2, T1002
  [SSH] Copying payload...
  [SSH] Executing /tmp/payload.exe...
  ✓ DETECTED: Process killed by EDR
  [Reset] Clone 2 → snapshot base
  
Round 3: Clone 3, T1003
  ...
```

**Metrics (saved to `metrics.json`):**
- Total rounds
- Detection rate
- Evasion rate
- List of escaped techniques

### Step 3: Report

```bash
python edr_game_cli.py report --session my-game-1
```

Output:
```
============================================================
EDR ADVERSARIAL GAME REPORT - Session: my-game-1
============================================================
Total Rounds:     100
Detected:         87 (87.0%)
Escaped:          13 (13.0%)
============================================================

Techniques that ESCAPED:
  1. T1055 (process-hollowing)
     Time: 2026-08-17T14:32:15.123456

  2. T1106 (dll-injection)
     Time: 2026-08-17T14:33:22.654321
```

---

## Full Orchestrator (One Command)

Run the complete pipeline automatically:

```bash
python run_edr_game_full.py \
  --session test-s1 \
  --base-image /path/to/base.qcow2 \
  --edr sentinelone \
  --clones 3 \
  --rounds 100
```

This runs: **setup → play → extract-logs → report**

---

## Advanced Usage

### Compare Multiple Sessions

Test different EDR solutions or payloads:

```bash
# Run session 1 (SentinelOne)
python run_edr_game_full.py --session test-s1 --edr sentinelone --rounds 100

# Run session 2 (CrowdStrike)
python run_edr_game_full.py --session test-cs --edr crowdstrike --rounds 100

# Compare
python edr_game_cli.py compare --sessions test-s1,test-cs
```

Output:
```
======================================================================
SESSION COMPARISON
======================================================================
Session              Total    Detected     Escaped      Rate
----------------------------------------------------------------------
test-s1              100      87           13           13.0%
test-cs              100      94           6            6.0%
```

### Extract and Analyze Logs

```bash
# Extract logs from specific clone
python edr_game_cli.py extract-logs --session my-game-1 --clone-id 1

# Logs saved to: ~/.edr_game/sessions/my-game-1/logs/clone-1-logs.json
```

---

## Troubleshooting

### "Cannot connect to libvirt"

**Error:** `libvirtError: Failed to connect to socket`

**Solution:**
```bash
# Start libvirtd
sudo systemctl start libvirtd

# Add user to groups
sudo usermod -aG libvirt $USER
sudo usermod -aG kvm $USER

# Re-login
su - $USER
```

### "Clone creation fails"

**Error:** `qemu-img: Error creating QCOW2 snapshot`

**Solution:**
```bash
# Verify base image exists and is readable
ls -lh /path/to/base.qcow2

# Check disk space
df -h /path/to/

# Ensure image is not locked by another VM
virsh list --all

# Try with absolute path
python edr_game_cli.py setup ... --base-image $(pwd)/base.qcow2
```

### "SSH timeout to clone"

**Error:** `Timeout connecting to 192.168.122.101`

**Solution:**
```bash
# Check if clone is running
virsh list --all

# Console into clone for debugging
virsh console clone-1

# Verify network bridge
brctl show

# Ensure guest has SSH server and network
# (Need to test base image manually first)
```

### "EDR logs extraction fails"

**Error:** `Connection refused / Permission denied`

**Solution:**
```bash
# Verify SSH access to clone
ssh root@192.168.122.101 "echo test"

# Check if EDR logs exist in clone
ssh root@192.168.122.101 "ls -la 'C:\\ProgramData\\SentinelOne\\agent_data\\logs\\'"

# Try manual QCOW2 mount instead
# (See Advanced: Manual Log Extraction below)
```

---

## Understanding Results

### Metrics Explained

| Metric | Meaning |
|--------|---------|
| **Total Rounds** | Payloads executed |
| **Detected** | EDR blocked/killed process |
| **Escaped** | Process stayed alive = evasion success |
| **Detection Rate** | Detected / Total |
| **Evasion Rate** | Escaped / Total |

### Escaped Techniques Analysis

Each escaped technique in the report shows:
- **Technique ID** (MITRE ATT&CK ID)
- **Technique Name** (e.g., T1055 = Process Injection)
- **Timestamp** (when it escaped)

**Next steps for each escape:**
1. **Analyze the payload** → What made it evade?
2. **Create variant** → Mutate & retry
3. **Extract EDR logs** → Why wasn't it detected?
4. **Document pattern** → Use in future tests

---

## Advanced: Payload Development

### MITRE Technique ID Mapping

```python
MITRE_TECHNIQUES = {
    "T1001": "Data Obfuscation",
    "T1005": "Data Collection",
    "T1011": "Exfiltration Over Command & Control Channel",
    "T1055": "Process Injection",
    "T1059": "Command Line Interface",
    "T1106": "Native API",
    "T1543": "Create or Modify System Process",
    "T1547": "Boot or Logon Autostart Execution",
    "T1562": "Impair Defenses",
}
```

### Creating Custom Payloads

See `payload_generator.py` (separate) for:
- Shellcode obfuscation
- MITRE technique encoding
- Direct system call injection
- EDR bypass signatures

---

## Advanced: Manual Log Extraction

If SSH extraction fails, extract QCOW2 directly:

```bash
# 1. Mount QCOW2 image
sudo modprobe nbd max_part=8
sudo qemu-nbd --connect=/dev/nbd0 ~/.edr_game/sessions/my-game-1/clone-1.qcow2

# 2. Mount Windows partition
sudo mount -o ro /dev/nbd0p2 /mnt/clone-1

# 3. Extract logs
sudo find /mnt/clone-1/ProgramData/SentinelOne -name "*.log" -exec cat {} \;

# 4. Cleanup
sudo umount /mnt/clone-1
sudo qemu-nbd --disconnect /dev/nbd0
```

---

## Performance Tips

### Optimize Setup

```bash
# Use SSD for QCOW2 images
sudo mkdir -p /fast_ssd/edr_game
sudo chown $USER:$USER /fast_ssd/edr_game

# Symlink session directory
ln -s /fast_ssd/edr_game ~/.edr_game/sessions
```

### Parallel Clones

```bash
# More clones = faster rounds (but more RAM needed)
python edr_game_cli.py setup ... --clones 5

# Each round uses next clone, reducing wait time
```

### Increase Rounds

```bash
# 1000 rounds with 3 clones ≈ 1-2 hours
python edr_game_cli.py play --session my-game-1 --rounds 1000
```

---

## Architecture

### File Structure

```
~/.edr_game/
└── sessions/
    └── my-game-1/
        ├── config.json           # Session config (EDR type, clones, etc)
        ├── metrics.json          # Results (detection rate, escapes)
        ├── logs/                 # Extracted EDR logs per clone
        │   ├── clone-1-logs.json
        │   ├── clone-2-logs.json
        │   └── clone-3-logs.json
        ├── clone-1.qcow2         # Clone disk images (COW layer)
        ├── clone-2.qcow2
        └── clone-3.qcow2
```

### Core Components

**edr_game_engine.py**
- Manages libvirt VMs (create, inject, detect, reset)
- Monitors EDR detection via SSH/process checks
- Saves metrics

**edr_log_extractor.py**
- Pulls EDR logs via SSH, QCOW2 mount, or SMB
- Parses Windows Event Log, SentinelOne logs, CrowdStrike logs
- Extracts threat/alert data

**edr_game_cli.py**
- User interface (setup, play, report, compare)
- Session management

**run_edr_game_full.py**
- Orchestrator script (runs full pipeline)

---

## Limitations & Future Work

### Current Limitations

- **Payloads are dummy executables** (non-functional for testing evasion techniques)
  - Use real C2/shellcode generators (Metasploit, Cobalt Strike, etc.)
- **Detection check is process-based** (checks if process still alive)
  - Doesn't capture in-memory EDR detection
- **Single base image** (no multi-OS testing)

### Future Enhancements

- Real shellcode injection (msfvenom, custom C2)
- Behavioral detection (network calls, file I/O)
- Multi-OS testing (Windows, Linux)
- Distributed clones (multiple hosts)
- Web dashboard for results
- Automated evasion technique generation

---

## References

- [MITRE ATT&CK](https://attack.mitre.org/)
- [libvirt API](https://libvirt.org/docs/virshcmdref/)
- [QEMU/KVM](https://www.qemu.org/)
- [SentinelOne Documentation](https://support.sentinelone.com/)
- [CrowdStrike Documentation](https://www.crowdstrike.com/blog/)

---

## License

Part of **AngryOxide** project. See LICENSE.md

---

## Support

For issues, questions, or contributions:
- Check `QUICK_REFERENCE.md` for common commands
- Review `run_edr_game_full.py` for orchestrator options
- Inspect `~/.edr_game/sessions/*/metrics.json` for raw data
