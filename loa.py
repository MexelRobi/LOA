"""Application entry point for the LOA interactive assistant."""

import argparse
import subprocess
import sys
import webbrowser

from loa_cryptex import bootstrap as _cryptex_bootstrap
from loa_cryptex import mark_healthy

# The Cryptex overlay must be attached before any other loa_* module is
# imported; only then do patched modules win over the compiled ones.
CRYPTEX_BOOT = _cryptex_bootstrap()

from loa_storage import load_config  # noqa: E402  (must follow the bootstrap)


def _run_patch_command(args: argparse.Namespace) -> int:
    """Handle the Cryptex management flags without starting the assistant."""
    from loa_cryptex import CryptexError, install_patch_archive, patch_status_report
    from loa_cryptex import deactivate_patch

    try:
        if args.apply_patch:
            result = install_patch_archive(args.apply_patch)
            print(f"Installed and activated patch {result['patch_id']}.")
            if result.get("restart_required"):
                print("Restart LOA for the patch to take effect.")
            return 0
        if args.rollback_patch:
            result = deactivate_patch()
            if result.get("patch_id") is None:
                print("No patch overlay is active.")
                return 0
            print(f"Deactivated patch {result['patch_id']}.")
            print("Restart LOA to run the unpatched base binary.")
            return 0
        report = patch_status_report(include_remote=False)
    except CryptexError as error:
        print(f"Patch operation failed ({error.code}): {error}")
        return 1
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Patch operation failed: {error}")
        return 1

    print(f"Cryptex root: {report['cryptex_root']}")
    print(f"State: {report['state']}")
    print(f"Patch: {report['patch_id'] or 'none'}")
    print(f"Overlay attached in this process: {'yes' if report['overlay_active'] else 'no'}")
    print(f"Binary: {report['binary_path']}")
    print(f"Binary SHA-256: {report['binary_sha256'] or 'unavailable'}")
    if report["binary_hash_source"] != "binary":
        print(f"Binary hash source: {report['binary_hash_source']}")
    if report["disabled_reason"]:
        print(f"Disabled reason: {report['disabled_reason']}")
        if report["disabled_detail"]:
            print(f"Disabled detail: {report['disabled_detail']}")
    if report["boot_reason"]:
        detail = f": {report['boot_detail']}" if report["boot_detail"] else ""
        print(f"Boot decision: {report['boot_reason']}{detail}")
    if report["patches"]:
        print("Installed patches:")
        for entry in report["patches"]:
            markers = []
            if entry.get("active"):
                markers.append("active")
            if entry.get("installed"):
                markers.append("installed")
            marker = f" [{', '.join(markers)}]" if markers else ""
            compatibility = entry.get("compatibility") or "unknown"
            print(f"  {entry['patch_id']} ({compatibility}){marker}")
    else:
        print("Installed patches: none")
    if report["sources"]:
        print("Patch sources:")
        for source in report["sources"]:
            print(f"  {source['id']} ({source['type']}): {source['location']}")
    else:
        print("Patch sources: none configured")
    for warning in report["warnings"]:
        print(f"Warning: {warning}")
    for failure in report["source_errors"]:
        print(f"Source error ({failure.get('source_id')}): {failure.get('detail')}")
    return 0


def main() -> int:
    """Load saved settings and start LOA's mobile web interface."""
    parser = argparse.ArgumentParser(description="Local Operating Assistant")
    web_mode = parser.add_mutually_exclusive_group()
    web_mode.add_argument(
        "--web",
        action="store_true",
        help="start an authenticated mobile web chat on the local network",
    )
    web_mode.add_argument(
        "--install-service",
        "--install-web-service",
        dest="install_web_service",
        action="store_true",
        help="install and start LOA web chat in the background at login",
    )
    web_mode.add_argument(
        "--uninstall-service",
        "--uninstall-web-service",
        dest="uninstall_web_service",
        action="store_true",
        help="stop and remove the LOA web background service",
    )
    web_mode.add_argument(
        "--status",
        "--web-service-status",
        dest="web_service_status",
        action="store_true",
        help="show whether the LOA web background service is running",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="LOA version information unavailable",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="web server bind address (default: all network interfaces)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="web server port (default: 8765)",
    )
    parser.add_argument(
        "--reset-web-password",
        action="store_true",
        help="replace the saved mobile web password before starting web mode",
    )
    parser.add_argument(
        "--certfile",
        help="TLS certificate file for HTTPS browser connections",
    )
    parser.add_argument(
        "--keyfile",
        help="TLS private key file paired with --certfile",
    )
    patches = parser.add_argument_group("Cryptex patch overlay")
    patches.add_argument(
        "--apply-patch",
        metavar="ARCHIVE",
        help="verify and install a .loapatch archive, then activate it",
    )
    patches.add_argument(
        "--rollback-patch",
        action="store_true",
        help="deactivate the active patch overlay and keep the files on disk",
    )
    patches.add_argument(
        "--patch-status",
        action="store_true",
        help="show patch overlay state, sources, and installed patches",
    )
    args = parser.parse_args()

    if args.apply_patch or args.rollback_patch or args.patch_status:
        return _run_patch_command(args)

    web_operation = args.web or args.install_web_service
    if args.reset_web_password and not args.web:
        parser.error("--reset-web-password requires --web")
    if bool(args.certfile) != bool(args.keyfile):
        parser.error("--certfile and --keyfile must be provided together")
    if (args.certfile or args.keyfile) and not web_operation:
        parser.error("--certfile and --keyfile require --web or --install-web-service")
    if (args.host != "0.0.0.0" or args.port != 8765) and not web_operation:
        parser.error("--host and --port require --web or --install-web-service")

    if not (
        args.web
        or args.install_web_service
        or args.uninstall_web_service
        or args.web_service_status
    ):
        from loa_service import running_web_service_url

        try:
            url = running_web_service_url()
        except RuntimeError:
            url = None
        if url:
            if sys.platform == "darwin":
                subprocess.run(["/usr/bin/open", url], check=False)
            else:
                webbrowser.open(url)
            print(f"Opened LOA WebUI at {url}")
            return 0
        print("LOA web background service is not running.")
        print("Install and start it first with: loa --install-web-service")
        print("Check its status anytime with: loa --web-service-status")
        return 1

    try:
        config = load_config()
    except RuntimeError as error:
        print(error)
        return 1

    # Config loaded successfully, so this startup is healthy: confirm the
    # Cryptex overlay instead of leaving it on probation. The --web path is
    # confirmed later in run_web_server(), once the socket is really bound, so
    # a failing server start still rolls the patch back on the next boot.
    if not args.web:
        mark_healthy()

    if args.install_web_service:
        from loa_service import install_web_service

        try:
            plist_path = install_web_service(
                host=args.host,
                port=args.port,
                certfile=args.certfile,
                keyfile=args.keyfile,
            )
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Could not install the LOA web background service: {error}")
            return 1
        print(f"LOA web background service installed and started: {plist_path}")
        print("It will start automatically when you sign in.")
        from loa_web import lan_ip_address

        service_host = args.host
        if service_host == "0.0.0.0":
            service_host = lan_ip_address() or "127.0.0.1"
        scheme = "https" if args.certfile else "http"
        print(f"Open {scheme}://{service_host}:{args.port}/ on a device on the same network.")
    elif args.uninstall_web_service:
        from loa_service import uninstall_web_service

        try:
            if uninstall_web_service():
                print("LOA web background service stopped and removed.")
            else:
                print("LOA web background service is not installed.")
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Could not remove the LOA web background service: {error}")
            return 1
    elif args.web_service_status:
        from loa_service import web_service_status

        try:
            print(web_service_status())
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Could not check the LOA web background service: {error}")
            return 1
    elif args.web:
        print("Loading web server dependencies...", flush=True)
        try:
            from loa_web import run_web_server

            run_web_server(
                config,
                host=args.host,
                port=args.port,
                reset_password=args.reset_web_password,
                certfile=args.certfile,
                keyfile=args.keyfile,
            )
        except KeyboardInterrupt:
            print("\nWeb chat stopped.")
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            print(f"Could not start the web server: {error}")
            return 1
    return 0


if __name__ == "__main__":
    from loa_cryptex import mark_healthy, report_boot_failure

    try:
        _exit_code = main()
    except BaseException as _error:  # noqa: BLE001 - roll back on any crash
        report_boot_failure("boot_error", f"{type(_error).__name__}: {_error}")
        raise
    if _exit_code == 0:
        mark_healthy()
    raise SystemExit(_exit_code)
