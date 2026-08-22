# EDR Adversarial Game - Quick Reference

## Installation (One-Time)

```bash
pip install libvirt-python
sudo apt-get install -y qemu-kvm libvirt-daemon virsh qemu-utils
sudo systemctl start libvirtd
sudo usermod -aG libvirt,kvm $USER
# Re-login
```

## Common Commands

### Full Pipeline (Everything)
```bash
python run_edr_game_full.py \
  --session my-test-1 \
  --base-image /path/to/base.qcow2 \
  --edr sentinelone \
  --clones 3 \
  --rounds 100
```

### Step-by-Step

**1. Setup (Create clones)**
```bash
python edr_game_cli.py setup \
  --session my-test-1 \
  --base-image /path/to/base.qcow2 \
  --edr sentinelone \
  --clones 3
```

**2. Play (Run rounds)**
```bash
python edr_game_cli.py play --session my-test-1 --rounds 100
```

**3. Report (See results)**
```bash
python edr_game_cli.py report --session my-test-1
```

**4. Extract Logs (Optional)**
```bash
python edr_game_cli.py extract-logs --session my-test-1 --clone-id 1
```

### Compare Sessions
```bash
python edr_game_cli.py compare --sessions my-test-1,my-test-2
```

## File Locations

```
~/.edr_game/sessions/
├── my-test-1/
│   ├── config.json          ← Session config
│   ├── metrics.json         ← Results (detection rate, escapes)
│   ├── logs/                ← Extracted EDR logs
│   └── clone-*.qcow2        ← VM disk images
```

## Key Metrics

| Metric | Meaning |
|--------|---------|
| **Total Rounds** | Payloads tested |
| **Detected** | EDR caught it |
| **Escaped** | Evasion success ⭐ |
| **Detection Rate** | Detected / Total |
| **Evasion Rate** | Escaped / Total |

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `libvirtError: Failed to connect` | `sudo systemctl start libvirtd && su - $USER` |
| `Cannot create QCOW2` | Check disk space, verify base image path |
| `SSH timeout` | Clone may not have SSH. Test base image manually first |
| `EDR logs not extracted` | Try manual mount: `qemu-nbd --connect=/dev/nbd0 clone.qcow2` |

## Result Interpretation

### High Detection Rate (80%+)
- EDR is effective
- Few evasion techniques work
- Focus on new obfuscation strategies

### High Evasion Rate (20%+)
- EDR has gaps
- Techniques in report are exploitable
- Document for further research

### Example Report
```
Total Rounds:     100
Detected:         87 (87%)
Escaped:          13 (13%) ⭐

Techniques that ESCAPED:
  1. T1055 (process-hollowing)
  2. T1106 (dll-injection)
  3. T1562 (impair-defenses)
```

## EDR Types Supported

- `sentinelone` (SentinelOne)
- `crowdstrike` (CrowdStrike)
- `generic` (Other EDRs)

## Manual Checks

### Is libvirt running?
```bash
virsh list
```

### See VMs
```bash
virsh list --all
```

### SSH into clone
```bash
ssh root@192.168.122.101
```

### Check clone logs
```bash
virsh console clone-1
```

### Kill session (cleanup)
```bash
# Stop all clones
for i in 1 2 3; do virsh destroy clone-$i 2>/dev/null; done
for i in 1 2 3; do virsh undefine clone-$i 2>/dev/null; done

# Remove session data
rm -rf ~/.edr_game/sessions/my-test-1/
```

## Performance

| Setup | Time | RAM | Notes |
|-------|------|-----|-------|
| 3 clones, 100 rounds | 1-2 hours | 16GB | Conservative |
| 5 clones, 100 rounds | 30-45 min | 24GB+ | Faster, more resource-heavy |
| 1 clone, 1000 rounds | 8-10 hours | 8GB | Slower but thorough |

## Next Steps

1. **Prepare base image**: Install EDR, snapshot
2. **Run full pipeline**: `python run_edr_game_full.py ...`
3. **Analyze escapes**: See metrics.json for escaped techniques
4. **Create variants**: Modify payloads based on escapes
5. **Iterate**: Re-run sessions with new payloads

## Pro Tips

- **SSH keys**: Set up passwordless SSH to clones for faster execution
- **Disk space**: Use SSD for base images (`/fast_ssd/edr_game/`)
- **Parallel runs**: Different sessions in parallel (different base images)
- **Logs**: Always extract logs after sessions → find EDR blind spots

---

**More details:** See `EDR_GAME_README.md`
