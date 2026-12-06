"""Controlled IPv4, naming, segmentation and telemetry exercises."""

from learning.workspace_definitions import field, finding, lab, probe, stage

PATH = "network-fundamentals"
LAN = "192.0.2.0/27"


def net(slug, title, difficulty, description, objective, stages, feedback, **extras):
    return lab(PATH, slug, title, difficulty, description, objective, stages, feedback, **extras)


NETWORK = [
    net(
        "field-station-connectivity",
        "Field Station Connectivity",
        "easy",
        "A workstation in a fictional field station was assigned an address from the wrong subnet.",
        "Give the workstation a free address on 192.0.2.0/27 and configure its gateway. "
        "It must reach the file server at 192.0.2.12 and the monitoring host at 198.51.100.40. "
        "The router is 192.0.2.1; addresses .2, .3 and .12 are occupied.",
        [
            stage(
                "Restore local and remote reachability",
                [
                    field("interface", "Workstation address with prefix", "192.0.2.49/27"),
                    field("gateway", "Default gateway", "192.0.2.33"),
                ],
                [
                    probe(
                        "Ping the file server",
                        "ping",
                        True,
                        peer="192.0.2.12",
                        lan=LAN,
                        router="192.0.2.1",
                        reserved=["192.0.2.1", "192.0.2.2", "192.0.2.3", "192.0.2.12"],
                    ),
                    probe(
                        "Ping remote monitoring",
                        "ping",
                        True,
                        peer="198.51.100.40",
                        lan=LAN,
                        router="192.0.2.1",
                        reserved=["192.0.2.1", "192.0.2.2", "192.0.2.3", "192.0.2.12"],
                    ),
                ],
                "The prefix partitions the address range.",
                "Pick a free host in .4 through .30, excluding .12, then use the station router.",
            )
        ],
        "A gateway must be reachable on the local link. Many unassigned workstations can use it.",
        tools=("subnet",),
    ),
    net(
        "warehouse-longest-prefix",
        "Warehouse Longest Prefix",
        "medium",
        "A warehouse router sends scanner traffic to the wrong uplink after a migration.",
        "Use west for the 203.0.113.0/24 warehouse network, scanners for 203.0.113.64/26, "
        "and uplink for everything outside the warehouse. Rows use 'CIDR interface'.",
        [
            stage(
                "Repair the forwarding table",
                [
                    field(
                        "routes", "Routes", "203.0.113.0/24 west\n0.0.0.0/0 uplink", multiline=True
                    ),
                ],
                [
                    probe("Warehouse office packet", "route", "west", target="203.0.113.10"),
                    probe("Scanner segment packet", "route", "scanners", target="203.0.113.70"),
                    probe(
                        "Other scanner address",
                        "route",
                        "scanners",
                        target="203.0.113.126",
                        visible=False,
                    ),
                    probe("External packet", "route", "uplink", target="198.51.100.25"),
                    probe(
                        "Outside scanner segment",
                        "route",
                        "west",
                        target="203.0.113.128",
                        visible=False,
                    ),
                ],
                "For any destination, the longest matching prefix wins.",
                "Keep the broad warehouse route and add a more specific scanner route.",
            )
        ],
        "Specific exceptions can coexist with broader routes. The model "
        "honours longest-prefix match.",
        tools=("subnet",),
    ),
    net(
        "dispatch-dns-cutover",
        "Dispatch DNS Cutover",
        "medium",
        "A fictional dispatch service moved and its public training alias "
        "points at the retired host.",
        "Resolve dispatch.example and relay.example to 192.0.2.52, with the dispatch alias "
        "following the relay's A record. Keep status.example at 192.0.2.15. "
        "Each row is 'name A address' or 'name CNAME target'.",
        [
            stage(
                "Repair the training zone",
                [
                    field(
                        "records",
                        "Zone records",
                        "dispatch.example CNAME old.example\nrelay.example A 192.0.2.51\n"
                        "status.example A 192.0.2.15",
                        multiline=True,
                    ),
                ],
                [
                    probe("Resolve dispatch alias", "dns", "192.0.2.52", name="dispatch.example"),
                    probe("Resolve relay host", "dns", "192.0.2.52", name="relay.example"),
                    probe("Resolve status endpoint", "dns", "192.0.2.15", name="status.example"),
                    probe(
                        "Change relay address for a second fixture lookup",
                        "dns",
                        "192.0.2.53",
                        name="dispatch.example",
                        override={"relay.example": "192.0.2.53"},
                        visible=False,
                    ),
                ],
                "Look up the target of an alias until you reach an address record.",
                "Point the alias at relay.example so it follows subsequent address changes.",
            )
        ],
        "A CNAME follows another name; copying the same address into an independent A record "
        "would lose that relationship.",
    ),
    net(
        "support-firewall-order",
        "Support Firewall Order",
        "hard",
        "A training router places a broad allow rule ahead of a quarantine exception.",
        "Allow TCP port 443 from the support subnet 192.0.2.0/28, except quarantined "
        "host 192.0.2.7. Deny other traffic. First match wins, with default deny. "
        "Each row is 'allow|deny CIDR port'; use * for any port.",
        [
            stage(
                "Apply ordered firewall rules",
                [
                    field("rules", "Firewall rules", "allow 192.0.2.0/24 *", multiline=True),
                ],
                [
                    probe(
                        "Support host to HTTPS", "firewall", "allow", source="192.0.2.3", port=443
                    ),
                    probe(
                        "Quarantined host to HTTPS",
                        "firewall",
                        "deny",
                        source="192.0.2.7",
                        port=443,
                    ),
                    probe(
                        "Non-support host to HTTPS",
                        "firewall",
                        "deny",
                        source="192.0.2.17",
                        port=443,
                    ),
                    probe(
                        "Support host to SSH",
                        "firewall",
                        "deny",
                        source="192.0.2.3",
                        port=22,
                        visible=False,
                    ),
                    probe(
                        "Support range near upper end",
                        "firewall",
                        "allow",
                        source="192.0.2.14",
                        port=443,
                        visible=False,
                    ),
                    probe(
                        "Matches the complete support policy",
                        "firewall",
                        True,
                        policy="192.0.2.0/28",
                        quarantine="192.0.2.7",
                        port=443,
                        visible=False,
                    ),
                ],
                "An earlier broad allow can mask a later deny.",
                "Use a /32 exception first and a narrow network and port allow below it.",
            )
        ],
        "Rule order matters for first-match firewalls. The checks exercise "
        "permitted and denied paths.",
        tools=("subnet",),
    ),
    net(
        "studio-subnet-plan",
        "Studio Subnet Plan",
        "medium",
        "Two fictional studios share one training address allocation.",
        "Allocate two non-overlapping IPv4 subnets inside 198.51.100.0/25. The edit studio "
        "needs at least 45 usable host addresses and the audio studio at least 18.",
        [
            stage(
                "Allocate room networks",
                [
                    field("left", "Edit studio CIDR", "198.51.100.0/27"),
                    field("right", "Audio studio CIDR", "198.51.100.16/28"),
                ],
                [
                    probe(
                        "Edit capacity inside parent",
                        "subnet-plan",
                        True,
                        side="left",
                        parent="198.51.100.0/25",
                        hosts=45,
                        mode="capacity",
                    ),
                    probe(
                        "Audio capacity inside parent",
                        "subnet-plan",
                        True,
                        side="right",
                        parent="198.51.100.0/25",
                        hosts=18,
                        mode="capacity",
                    ),
                    probe("Subnets overlap", "subnet-plan", False, mode="overlap"),
                ],
                "Usable IPv4 capacity excludes the network and broadcast addresses here.",
                "A /26 and /27 can coexist in the parent if their network boundaries "
                "do not overlap.",
            )
        ],
        "Subnet sizing is driven by capacity, containment and overlap. "
        "Different placements can pass.",
        tools=("subnet",),
    ),
    net(
        "guest-dhcp-pool",
        "Guest DHCP Pool",
        "medium",
        "A visitor network's DHCP pool overlaps addresses assigned to infrastructure.",
        "Choose an inclusive DHCP range inside 203.0.113.0/26 with at least 30 leases. "
        "Exclude static infrastructure .1, .2 and .62.",
        [
            stage(
                "Plan a safe lease pool",
                [
                    field("start", "First lease address", "203.0.113.2"),
                    field("end", "Last lease address", "203.0.113.17"),
                ],
                [
                    probe(
                        "Pool yields at least 30 usable leases",
                        "dhcp",
                        True,
                        mode="capacity",
                        lan="203.0.113.0/26",
                        leases=30,
                    ),
                    *[
                        probe(
                            f"Pool includes infrastructure .{n}",
                            "dhcp",
                            False,
                            mode="reserve",
                            lan="203.0.113.0/26",
                            address=f"203.0.113.{n}",
                            visible=n != 62,
                        )
                        for n in (1, 2, 62)
                    ],
                ],
                "The pool may be any sufficiently large consecutive free range.",
                "Choose a start above .2 and an end below .62, counting both ends.",
            )
        ],
        "Separating reserved and leased addresses prevents conflicts without changing the subnet.",
        tools=("subnet",),
    ),
    net(
        "tunnel-mtu-budget",
        "Tunnel MTU Budget",
        "easy",
        "A training tunnel can pass small probes, but larger unfragmented "
        "probes are being dropped.",
        "Find the largest local MTU setting compatible with the path. Set it so the "
        "1,372-byte payload succeeds but 1,373 bytes fails. Use 28 bytes of IPv4 and ICMP headers.",
        [
            stage(
                "Recover packet size limit",
                [
                    field("mtu", "Local MTU (bytes)", "1500"),
                ],
                [
                    probe("Local MTU fits the tunnel", "mtu", True, mode="link", mtu=1400),
                    probe("1,372-byte payload", "mtu", True, mode="probe", mtu=1400, payload=1372),
                    probe("1,373-byte payload", "mtu", False, mode="probe", mtu=1400, payload=1373),
                ],
                "A probe's payload is smaller than the full IPv4 packet.",
                "Add the stated header sizes to the largest working payload.",
            )
        ],
        "Tunnels consume space. A path MTU check tests the whole packet size, including headers.",
    ),
    net(
        "exhibit-vlan-repair",
        "Exhibit VLAN Repair",
        "hard",
        "A fictional exhibit lost remote media and management access after a switch replacement.",
        "Assign the display port to VLAN 30 and the manager port to VLAN 90. Carry both on "
        "the inter-switch trunk while keeping guest VLAN 50 off that trunk.",
        [
            stage(
                "Restore access-port assignment",
                [
                    field("display", "Display access VLAN", "50"),
                    field("manager", "Manager access VLAN", "30"),
                ],
                [
                    probe(
                        "Local display segment", "vlan", True, port="display", vlan=30, remote=False
                    ),
                    probe(
                        "Local management segment",
                        "vlan",
                        True,
                        port="manager",
                        vlan=90,
                        remote=False,
                    ),
                ],
                "Access ports carry a single VLAN in this model.",
                "Choose one role-specific VLAN per port.",
            ),
            stage(
                "Restore tagged trunk reachability",
                [
                    field("trunk", "Allowed trunk VLANs", "30, 50", "Comma-separated VLAN IDs."),
                ],
                [
                    probe(
                        "Display reaches remote peer",
                        "vlan",
                        True,
                        port="display",
                        vlan=30,
                        remote=True,
                    ),
                    probe(
                        "Manager reaches remote peer",
                        "vlan",
                        True,
                        port="manager",
                        vlan=90,
                        remote=True,
                    ),
                    probe(
                        "Guest VLAN crosses trunk",
                        "vlan",
                        False,
                        port="guest",
                        vlan=50,
                        fixed_vlan=50,
                        remote=True,
                        visible=False,
                    ),
                ],
                "Remote peers also need their VLAN allowed on the trunk.",
                "Check the allowed tag list independently of the access VLAN assignments.",
            ),
        ],
        "VLAN membership and trunk transport are separate constraints. A local ping cannot prove "
        "that a remote switch receives the VLAN.",
    ),
    net(
        "packet-capture-desk",
        "Packet Capture Desk",
        "hard",
        "A fictional printing client reaches a server but fails to establish one connection.",
        "Correlate the DNS mapping and packet export. Record the first flow with SYN but no "
        "SYN-ACK for print.example and the service port receiving the unanswered requests.",
        [
            stage(
                "Identify the target address",
                [field("address", "Resolved IPv4 address")],
                [finding("address", "192.0.2.42")],
                "Read the name resolution export.",
                "Do not confuse the monitor address with the print address.",
            ),
            stage(
                "Identify the incomplete handshake",
                [
                    field("flow", "Flow ID"),
                    field("port", "Destination port"),
                ],
                [finding("flow", "F12"), finding("port", "631")],
                "Check the flow flags in capture.txt.",
                "The relevant flow repeats SYN without a SYN-ACK from the destination.",
            ),
        ],
        "Transport flags localise where a connection stalls. The capture alone does not establish "
        "why the destination failed to respond.",
        files={
            "dns.txt": "print.example A 192.0.2.42\nmonitor.example A 192.0.2.61",
            "capture.txt": "F11 192.0.2.61:443 SYN -> SYN-ACK -> ACK\n"
            "F12 192.0.2.42:631 SYN -> SYN -> SYN\n"
            "F13 192.0.2.42:443 SYN -> SYN-ACK -> ACK",
        },
        tools=("open", "search"),
    ),
]
