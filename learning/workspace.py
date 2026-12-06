"""Pure, bounded operations for fictional training workspaces."""

import base64
import binascii
import hashlib
import hmac
import ipaddress
import json
import re
from urllib.parse import urlsplit

MAX_ENTRY = 512
MAX_TOOL_INPUT = 2048

TOOLS = {
    "open": "Read evidence file",
    "search": "Search evidence text",
    "sha256-file": "SHA-256 of evidence file",
    "hex-file": "Hex view of evidence file",
    "base64": "Decode Base64 text",
    "hex": "Decode hexadecimal text",
    "binary": "Decode 8-bit binary text",
    "caesar": "Decrypt Caesar shift",
    "vigenere": "Decrypt Vigenère",
    "xor": "Decode hexadecimal XOR",
    "sha256": "SHA-256 of UTF-8 text",
    "crc32": "CRC-32 checksum of evidence file",
    "hmac": "HMAC-SHA-256 of UTF-8 text",
    "jwt": "Read JWT header and claims",
    "subnet": "Inspect IPv4 subnet",
}


def artifact(file):
    if "hex" in file:
        return bytes.fromhex(file["hex"])
    return file["text"].encode("utf-8")


def shift_text(value, key):
    output = []
    position = 0
    for char in value:
        if "A" <= char <= "Z" or "a" <= char <= "z":
            first = ord("A") if char.isupper() else ord("a")
            char = chr(first + (ord(char) - first - key[position % len(key)]) % 26)
            position += 1
        output.append(char)
    return "".join(output)


def ipv4(value):
    return ipaddress.IPv4Address(value)


def network(value):
    return ipaddress.IPv4Network(value, strict=False)


def _file_tool(operation, file):
    data = artifact(file)
    if operation == "crc32":
        return f"{binascii.crc32(data):08x}"
    if operation == "sha256-file":
        return hashlib.sha256(data).hexdigest()
    if operation == "hex-file":
        return "\n".join(
            f"{offset:04x}  {data[offset : offset + 16].hex(' ')}"
            for offset in range(0, len(data), 16)
        )
    if "text" not in file:
        return "Binary evidence. Use the hex view to inspect its bytes."
    return file["text"]


def run_tool(workspace, operation, *, filename="", value="", key=""):
    """Read only named fixtures and transform bounded strings. Never run learner input as code."""
    if operation not in workspace["tools"] or operation not in TOOLS:
        raise ValueError("Choose a tool available in this workspace.")
    if len(value) > MAX_TOOL_INPUT or len(key) > 128:
        raise ValueError("Shorten the tool input.")
    files = workspace["files"]
    try:
        if operation in ("open", "sha256-file", "hex-file", "crc32"):
            if filename not in files:
                raise ValueError("Select an evidence file.")
            return _file_tool(operation, files[filename])
        if operation == "search":
            if not value.strip():
                raise ValueError("Enter a phrase to search for.")
            matches = [
                f"{name}:{number}  {line}"
                for name, file in files.items()
                for number, line in enumerate(file.get("text", "").splitlines(), 1)
                if value.casefold() in line.casefold()
            ]
            return "\n".join(matches[:40]) or "No matching evidence lines."
        if operation == "sha256":
            return hashlib.sha256(value.encode()).hexdigest()
        if operation == "hmac":
            if not key:
                raise ValueError("Enter the supplied training key.")
            return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()
        if operation == "base64":
            return base64.b64decode("".join(value.split()), validate=True).decode()
        if operation == "hex":
            return bytes.fromhex(value).decode()
        if operation == "binary":
            octets = value.split()
            if not octets or any(not re.fullmatch(r"[01]{8}", octet) for octet in octets):
                raise ValueError("Separate 8-bit binary octets with spaces.")
            return bytes(int(octet, 2) for octet in octets).decode()
        if operation == "caesar":
            return shift_text(value, [int(key) % 26])
        if operation == "vigenere":
            if not re.fullmatch(r"[A-Za-z]+", key):
                raise ValueError("Use an ASCII letter key.")
            return shift_text(value, [ord(char) - 65 for char in key.upper()])
        if operation == "xor":
            data, secret = bytes.fromhex(value), bytes.fromhex(key)
            if not secret:
                raise ValueError("Enter a non-empty hexadecimal key.")
            return bytes(byte ^ secret[i % len(secret)] for i, byte in enumerate(data)).decode()
        if operation == "jwt":
            parts = value.split(".")
            if len(parts) != 3:
                raise ValueError("Enter a three-part training token.")
            objects = [
                json.loads(
                    base64.b64decode(piece + "=" * (-len(piece) % 4), altchars=b"-_", validate=True)
                )
                for piece in parts[:2]
            ]
            if not all(isinstance(obj, dict) for obj in objects):
                raise ValueError("JWT header and claims must be objects.")
            return "Decoded only. Signature not verified.\n" + json.dumps(
                {"header": objects[0], "claims": objects[1]}, indent=2, ensure_ascii=True
            )
        if operation == "subnet":
            subnet = network(value)
            first = subnet.network_address + int(subnet.prefixlen < 31)
            last = subnet.broadcast_address - int(subnet.prefixlen < 31)
            return f"Network: {subnet}\nMask: {subnet.netmask}\nUsable endpoints: {first} to {last}"
    except (UnicodeError, ValueError, binascii.Error, RecursionError):
        raise ValueError("The input or key is not valid for this tool.") from None
    raise ValueError("Choose a supported tool.")


def _csv(value):
    return {entry.strip().casefold() for entry in value.split(",") if entry.strip()}


def cookie(config, case):
    flags = _csv(config["flags"])
    same_site = config["same_site"].casefold()
    if flags - {"secure", "httponly"} or same_site not in {"strict", "lax", "none"}:
        raise ValueError
    if case["mode"] == "script":
        return "httponly" not in flags
    if case["mode"] == "store":
        return same_site != "none" or "secure" in flags
    if case.get("http") and "secure" in flags:
        return False
    if case.get("cross_site"):
        return same_site == "none" or (same_site == "lax" and case.get("navigation", False))
    return True


def cors(config, case):
    origins, methods, headers = (_csv(config[name]) for name in ("origins", "methods", "headers"))
    credentials = config["credentials"].casefold()
    if credentials not in {"yes", "no"}:
        raise ValueError
    if "only_origins" in case:
        return origins <= set(case["only_origins"]) and methods <= set(case["only_methods"])
    credentialed = case.get("credentials", False)
    return (
        (case["origin"] in origins or ("*" in origins and not credentialed))
        and case["method"] in methods
        and set(case.get("headers", [])) <= headers
        and (not credentialed or credentials == "yes")
    )


def cache_response(config, case):
    directives = _csv(config["cache_control"])
    if {"public", "private"} <= directives:
        raise ValueError
    if "no-store" in directives or (case["shared"] and "private" in directives):
        return False
    ages = [item for item in directives if item.startswith("max-age=")]
    max_age = int(ages[0].split("=")[1]) if len(ages) == 1 else 0
    if max_age < 0:
        raise ValueError
    return case["age"] < max_age


def permissions(config, case):
    permissions = _csv(config[case["role"]])
    if permissions - {"read", "edit", "approve", "publish"}:
        raise ValueError
    return case["action"] in permissions


def session(config, case):
    idle, absolute = int(config["idle"]), int(config["absolute"])
    if not 0 < idle <= absolute <= 1440:
        raise ValueError
    return case["idle"] < idle and case["age"] < absolute


def upload(config, case):
    limit = int(config["max_kib"])
    if not 0 < limit <= 4096:
        raise ValueError
    verify = config["verify"].casefold()
    if verify not in {"yes", "no"}:
        raise ValueError
    extensions = _csv(config["extensions"])
    if "only_extensions" in case:
        return extensions <= set(case["only_extensions"])
    return (
        case["name"].rsplit(".", 1)[-1] in extensions
        and case["size"] <= limit
        and (verify == "no" or case["signature_ok"])
    )


def frame_policy(config, case):
    # This intentionally models only frame-ancestors semantics for the supplied origins.
    sources = set(config["ancestors"].casefold().split())
    if "'none'" in sources and len(sources) != 1:
        raise ValueError
    if "only_sources" in case:
        return sources <= set(case["only_sources"])
    return (
        case["origin"] in sources or "*" in sources or (case["same_origin"] and "'self'" in sources)
    )


def tls_redirect(config, case):
    status = int(config["redirect"])
    method = case["method"]
    if status == 0:
        return "http"
    if status not in {301, 302, 303, 307, 308}:
        raise ValueError
    if (status in {301, 302} and method == "POST") or (status == 303 and method != "HEAD"):
        return "GET"
    return method


def referer(config, case):
    policy = config["policy"].casefold()
    if policy == "no-referrer":
        return "None"
    if policy == "unsafe-url":
        return "Full URL"
    if policy == "same-origin":
        return "Full URL" if case["same"] else "None"
    if policy == "strict-origin-when-cross-origin":
        return "Full URL" if case["same"] else ("None" if case["downgrade"] else "Origin only")
    raise ValueError


def redirect_destination(config, case):
    hostnames = _csv(config["hostnames"])
    if "only_hosts" in case:
        return hostnames <= set(case["only_hosts"])
    target = urlsplit(case["target"])
    if not target.scheme and not target.netloc and case["target"].startswith("/"):
        return not case["target"].startswith("//")
    return target.scheme == "https" and target.netloc.casefold() in hostnames


def retention(config, case):
    keep = int(config["minutes"])
    if not 0 < keep <= 1440:
        raise ValueError
    clear = config["clear"].casefold()
    if clear not in {"yes", "no"}:
        raise ValueError
    return case["age"] < keep and not (case["logout"] and clear == "yes")


def ping(config, case):
    host = ipaddress.IPv4Interface(config["interface"])
    peer = ipv4(case["peer"])
    gateway = ipv4(config["gateway"]) if config["gateway"] else None
    usable = host.network.prefixlen >= 31 or host.ip not in (
        host.network.network_address,
        host.network.broadcast_address,
    )
    if host.network != network(case["lan"]):
        return False
    if not usable or host.ip == peer or any(host.ip == ipv4(x) for x in case.get("reserved", [])):
        return False
    if peer in host.network:
        return peer in network(case["lan"])
    return (
        gateway is not None
        and gateway in host.network
        and gateway != host.ip
        and str(gateway) == case.get("router")
    )


def route(config, case):
    destinations = []
    for line in config["routes"].splitlines():
        prefix, port = line.split()
        destinations.append((network(prefix), port.casefold()))
    target = ipv4(case["target"])
    return max(
        ((net.prefixlen, port) for net, port in destinations if target in net),
        key=lambda match: match[0],
        default=(-1, "no route"),
    )[1]


def dns(config, case):
    records = {}
    for line in config["records"].splitlines():
        name, kind, value = line.split()
        name, kind = name.rstrip(".").casefold(), kind.upper()
        if name in records or kind not in {"A", "CNAME"}:
            raise ValueError
        records[name] = (kind, str(ipv4(value)) if kind == "A" else value.rstrip(".").casefold())
    for name, value in case.get("override", {}).items():
        if records.get(name, ("", ""))[0] == "A":
            records[name] = ("A", str(ipv4(value)))
    target = case["name"].casefold()
    seen = set()
    while target in records and target not in seen:
        seen.add(target)
        kind, value = records[target]
        if kind == "A":
            return value
        target = value
    return "unresolved"


def firewall(config, case):
    rules = []
    for line in config["rules"].splitlines():
        decision, cidr, port = line.split()
        if decision not in {"allow", "deny"} or (port != "*" and not 1 <= int(port) <= 65535):
            raise ValueError
        rules.append((decision, ipaddress.IPv4Network(cidr), None if port == "*" else int(port)))

    def decision(address, port):
        return next(
            (
                action
                for action, prefix, selected_port in rules
                if address in prefix and (selected_port is None or selected_port == port)
            ),
            "deny",
        )

    if "policy" not in case:
        return decision(ipv4(case["source"]), case["port"])
    # CIDR boundaries partition the address space into intervals with identical rule matches.
    prefix = network(case["policy"])
    quarantined = ipv4(case["quarantine"])
    addresses = {0, int(quarantined), int(quarantined) + 1}
    for _, cidr, _ in [*rules, ("allow", prefix, None)]:
        addresses.update((int(cidr.network_address), int(cidr.broadcast_address) + 1))
    ports = {port for _, _, port in rules if port is not None} | {case["port"]}
    ports.add(next(port for port in range(1, 65536) if port not in ports))
    return all(
        (decision(address, port) == "allow")
        == (address in prefix and address != quarantined and port == case["port"])
        for boundary in addresses
        if boundary < 2**32
        for address in (ipaddress.IPv4Address(boundary),)
        for port in ports
    )


def subnet_plan(config, case):
    left, right = network(config["left"]), network(config["right"])
    if case["mode"] == "overlap":
        return left.overlaps(right)
    chosen = left if case["side"] == "left" else right
    return chosen.subnet_of(network(case["parent"])) and chosen.num_addresses - 2 >= case["hosts"]


def dhcp(config, case):
    start, end = ipv4(config["start"]), ipv4(config["end"])
    lan = network(case["lan"])
    if not lan.network_address < start <= end < lan.broadcast_address:
        return False
    if case["mode"] == "reserve":
        return start <= ipv4(case["address"]) <= end
    return int(end) - int(start) + 1 >= case["leases"]


def mtu(config, case):
    limit = int(config["mtu"])
    if not 576 <= limit <= 1500:
        raise ValueError
    actual = case["mtu"]
    if case["mode"] == "link":
        return limit <= actual
    return case["payload"] + 28 <= min(limit, actual)


def vlan(config, case):
    access = int(case.get("fixed_vlan") or config[case["port"]])
    allowed = {int(tag) for tag in _csv(config["trunk"])} if case["remote"] else set()
    if not 1 <= access <= 4094 or any(not 1 <= tag <= 4094 for tag in allowed):
        raise ValueError
    return access == case["vlan"] and (not case["remote"] or access in allowed)


SIMULATORS = {
    "cookie": cookie,
    "cors": cors,
    "cache": cache_response,
    "permissions": permissions,
    "session": session,
    "upload": upload,
    "frames": frame_policy,
    "redirect": tls_redirect,
    "referer": referer,
    "destination": redirect_destination,
    "retention": retention,
    "ping": ping,
    "route": route,
    "dns": dns,
    "firewall": firewall,
    "subnet-plan": subnet_plan,
    "dhcp": dhcp,
    "mtu": mtu,
    "vlan": vlan,
}


def simulate(rule, values):
    handler = SIMULATORS.get(rule["engine"])
    if not handler:
        raise ValueError("Unknown simulation.")
    try:
        return handler(values, rule["case"])
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        raise ValueError("Check the configuration format and try again.") from None


def checks_pass(stage, values):
    for rule in stage["rules"]:
        if "engine" in rule:
            try:
                if simulate(rule, values) != rule["expected"]:
                    return False
            except ValueError:
                return False
        else:
            actual = values[rule["field"]].strip()
            if rule.get("exact"):
                valid = actual == rule["expected"]
            else:
                valid = actual.casefold() == rule["expected"].casefold()
            if not valid:
                return False
    return True


def field_keys(workspace):
    return [field["key"] for stage in workspace["stages"] for field in stage["fields"]]


def validate_input(workspace, values):
    if not isinstance(values, dict) or set(values) != set(field_keys(workspace)):
        raise ValueError("Submit only the workspace fields.")
    if any(not isinstance(value, str) or len(value) > MAX_ENTRY for value in values.values()):
        raise ValueError("Workspace fields are limited to 512 characters.")
