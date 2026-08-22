#!/usr/bin/env python3
"""
EDR Adversarial Game - Full Orchestrator
Runs complete cycle: setup -> play -> extract -> report
"""
import subprocess
import sys
import logging
from pathlib import Path
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

def run_command(cmd, description):
    """Run a command and log output"""
    logger.info(f"\n{'='*60}")
    logger.info(f"STEP: {description}")
    logger.info(f"{'='*60}")

    try:
        result = subprocess.run(cmd, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Command failed: {e}")
        return False
    except KeyboardInterrupt:
        logger.warning("Interrupted by user")
        return False

def main():
    import argparse

    parser = argparse.ArgumentParser(description="EDR Game Full Orchestrator")
    parser.add_argument("--session", required=True, help="Session name")
    parser.add_argument("--base-image", required=True, help="Base QCOW2 image path")
    parser.add_argument("--edr", default="sentinelone", help="EDR type")
    parser.add_argument("--clones", type=int, default=3, help="Number of clones")
    parser.add_argument("--rounds", type=int, default=100, help="Game rounds")
    parser.add_argument("--no-setup", action="store_true", help="Skip setup phase")
    parser.add_argument("--no-extract", action="store_true", help="Skip log extraction")

    args = parser.parse_args()

    logger.info("🎮 EDR ADVERSARIAL GAME - FULL ORCHESTRATOR")
    logger.info(f"Session: {args.session}")
    logger.info(f"EDR: {args.edr}, Clones: {args.clones}, Rounds: {args.rounds}")

    # Phase 1: Setup
    if not args.no_setup:
        setup_cmd = [
            "python", "edr_game_cli.py", "setup",
            "--session", args.session,
            "--edr", args.edr,
            "--clones", str(args.clones),
            "--base-image", args.base_image
        ]
        if not run_command(setup_cmd, "Setup - Create clones and prepare VMs"):
            logger.error("Setup failed")
            return 1

    # Phase 2: Play
    play_cmd = [
        "python", "edr_game_cli.py", "play",
        "--session", args.session,
        "--rounds", str(args.rounds)
    ]
    if not run_command(play_cmd, "Play - Run game rounds"):
        logger.error("Play failed")
        return 1

    # Phase 3: Extract logs (optional)
    if not args.no_extract:
        for clone_id in range(1, args.clones + 1):
            extract_cmd = [
                "python", "edr_game_cli.py", "extract-logs",
                "--session", args.session,
                "--clone-id", str(clone_id)
            ]
            if not run_command(extract_cmd, f"Extract - Logs from clone {clone_id}"):
                logger.warning(f"Failed to extract logs from clone {clone_id}")

    # Phase 4: Report
    report_cmd = [
        "python", "edr_game_cli.py", "report",
        "--session", args.session
    ]
    if not run_command(report_cmd, "Report - Generate results"):
        logger.error("Report failed")
        return 1

    logger.info("\n" + "="*60)
    logger.info("✅ GAME COMPLETE")
    logger.info("="*60)

    return 0

if __name__ == "__main__":
    sys.exit(main())
