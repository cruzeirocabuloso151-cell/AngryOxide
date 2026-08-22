#!/usr/bin/env python3
"""
EDR Adversarial Game CLI
Commands: setup, play, extract-logs, report, compare
"""
import argparse
import json
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime
from edr_game_engine import EDRGameEngine
from edr_log_extractor import EDRLogExtractor

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

SESSIONS_DIR = Path.home() / ".edr_game" / "sessions"

class EDRGameCLI:
    def __init__(self):
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

    def cmd_setup(self, args):
        """Setup: Create session, prepare clones"""
        session_dir = SESSIONS_DIR / args.session
        session_dir.mkdir(parents=True, exist_ok=True)

        config = {
            "session_name": args.session,
            "edr_type": args.edr,
            "num_clones": args.clones,
            "base_image": args.base_image,
            "created_at": datetime.now().isoformat(),
            "status": "setup"
        }

        config_file = session_dir / "config.json"
        with open(config_file, "w") as f:
            json.dump(config, f, indent=2)

        logger.info(f"Session setup complete: {session_dir}")
        logger.info(f"Config: {args.edr} EDR, {args.clones} clones")

        # Initialize engine
        engine = EDRGameEngine(session_dir, args.edr)
        engine.connect()

        try:
            # Create clones from base image
            base_path = Path(args.base_image)
            for clone_id in range(1, args.clones + 1):
                logger.info(f"Creating clone {clone_id}...")
                engine.create_clone_from_snapshot(base_path, clone_id)
        finally:
            engine.disconnect()

        logger.info("Setup complete!")

    def cmd_play(self, args):
        """Play: Run fuzzing rounds"""
        session_dir = SESSIONS_DIR / args.session
        config_file = session_dir / "config.json"

        if not config_file.exists():
            logger.error(f"Session not found: {args.session}")
            return

        with open(config_file) as f:
            config = json.load(f)

        engine = EDRGameEngine(session_dir, config["edr_type"])
        engine.connect()

        try:
            num_rounds = args.rounds
            num_clones = config["num_clones"]

            for round_num in range(1, num_rounds + 1):
                clone_id = (round_num % num_clones) + 1
                technique = f"T{1000 + round_num:04d}"
                payload_path = session_dir / f"payload_{round_num}.exe"

                # Create dummy payload
                payload_path.write_bytes(b"PAYLOAD")

                logger.info(f"Round {round_num}: Clone {clone_id}, {technique}")

                # Inject
                injected = engine.inject_payload(clone_id, payload_path, technique)

                if injected:
                    import time
                    time.sleep(2)  # Wait for detection

                    # Check detection
                    detected, reason = engine.check_edr_detection(clone_id)

                    if detected:
                        logger.info(f"  ✓ DETECTED: {reason}")
                        engine.metrics["detected"] += 1
                        engine.reset_clone(clone_id)
                    else:
                        logger.info(f"  ✗ ESCAPED: {reason}")
                        engine.add_escape_record(technique, str(payload_path), technique)

                engine.metrics["total_rounds"] += 1

            engine.save_metrics()
            logger.info(f"Play session complete! {engine.metrics}")

        finally:
            engine.disconnect()

    def cmd_extract_logs(self, args):
        """Extract logs from clone"""
        session_dir = SESSIONS_DIR / args.session
        logs_dir = session_dir / "logs"
        logs_dir.mkdir(exist_ok=True)

        with open(session_dir / "config.json") as f:
            config = json.load(f)

        clone_id = args.clone_id
        clone_ip = f"192.168.122.{100 + clone_id}"

        extractor = EDRLogExtractor(clone_id, clone_ip, config["edr_type"])
        extractor.save_logs(logs_dir)

        logger.info(f"Logs extracted to {logs_dir}")

    def cmd_report(self, args):
        """Generate session report"""
        session_dir = SESSIONS_DIR / args.session
        metrics_file = session_dir / "metrics.json"

        if not metrics_file.exists():
            logger.error("No metrics found")
            return

        with open(metrics_file) as f:
            metrics = json.load(f)

        total = metrics.get("total_rounds", 0)
        detected = metrics.get("detected", 0)
        escaped = metrics.get("escaped", 0)

        detection_rate = (detected / total * 100) if total > 0 else 0
        evasion_rate = (escaped / total * 100) if total > 0 else 0

        print("\n" + "="*60)
        print(f"EDR ADVERSARIAL GAME REPORT - Session: {args.session}")
        print("="*60)
        print(f"Total Rounds:     {total}")
        print(f"Detected:         {detected} ({detection_rate:.1f}%)")
        print(f"Escaped:          {escaped} ({evasion_rate:.1f}%)")
        print("="*60)

        if metrics.get("escapes"):
            print("\nTechniques that ESCAPED:")
            for i, escape in enumerate(metrics["escapes"][:10], 1):
                print(f"  {i}. {escape['technique']} ({escape['technique_id']})")
                print(f"     Time: {escape['timestamp']}")

        print()

    def cmd_compare(self, args):
        """Compare multiple sessions"""
        sessions = args.sessions.split(",")

        print("\n" + "="*70)
        print("SESSION COMPARISON")
        print("="*70)
        print(f"{'Session':<20} {'Total':<8} {'Detected':<12} {'Escaped':<12} {'Rate':<10}")
        print("-"*70)

        for session_name in sessions:
            metrics_file = SESSIONS_DIR / session_name / "metrics.json"
            if metrics_file.exists():
                with open(metrics_file) as f:
                    metrics = json.load(f)

                total = metrics.get("total_rounds", 0)
                detected = metrics.get("detected", 0)
                escaped = metrics.get("escaped", 0)
                rate = (escaped / total * 100) if total > 0 else 0

                print(f"{session_name:<20} {total:<8} {detected:<12} {escaped:<12} {rate:.1f}%")

        print()

def main():
    parser = argparse.ArgumentParser(
        description="EDR Adversarial Game CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python edr_game_cli.py setup --session test-s1 --edr sentinelone --clones 3 --base-image /path/to/base.qcow2
  python edr_game_cli.py play --session test-s1 --rounds 100
  python edr_game_cli.py extract-logs --session test-s1 --clone-id 1
  python edr_game_cli.py report --session test-s1
  python edr_game_cli.py compare --sessions test-s1,test-cs
        """
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Setup
    setup_parser = subparsers.add_parser("setup", help="Setup new session")
    setup_parser.add_argument("--session", required=True, help="Session name")
    setup_parser.add_argument("--edr", choices=["sentinelone", "crowdstrike", "generic"],
                            default="sentinelone", help="EDR type")
    setup_parser.add_argument("--clones", type=int, default=3, help="Number of clones")
    setup_parser.add_argument("--base-image", required=True, help="Path to base QCOW2 image")

    # Play
    play_parser = subparsers.add_parser("play", help="Run game rounds")
    play_parser.add_argument("--session", required=True, help="Session name")
    play_parser.add_argument("--rounds", type=int, default=100, help="Number of rounds")

    # Extract logs
    logs_parser = subparsers.add_parser("extract-logs", help="Extract EDR logs")
    logs_parser.add_argument("--session", required=True, help="Session name")
    logs_parser.add_argument("--clone-id", type=int, required=True, help="Clone ID")

    # Report
    report_parser = subparsers.add_parser("report", help="Generate report")
    report_parser.add_argument("--session", required=True, help="Session name")

    # Compare
    compare_parser = subparsers.add_parser("compare", help="Compare sessions")
    compare_parser.add_argument("--sessions", required=True, help="Comma-separated session names")

    args = parser.parse_args()

    cli = EDRGameCLI()

    if args.command == "setup":
        cli.cmd_setup(args)
    elif args.command == "play":
        cli.cmd_play(args)
    elif args.command == "extract-logs":
        cli.cmd_extract_logs(args)
    elif args.command == "report":
        cli.cmd_report(args)
    elif args.command == "compare":
        cli.cmd_compare(args)

if __name__ == "__main__":
    main()
