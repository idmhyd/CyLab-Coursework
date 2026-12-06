# CyLab catalogue

The managed catalogue has 83 published labs. **New** identifies the 43 practical workspaces.
The existing 40 lab identifiers and progress are preserved.

## Web Security (23)

### Easy

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| CSRF Gap | `csrf-gap` | Http | — |
| Cache Leak | `cache-leak` | Http | — |
| Cookie Inspection | `cookie-inspection` | Http | — |
| Method-Preserving Upgrade **New** | `method-preserving-upgrade` | Simulation (redirect) | Configure the training gateway to upgrade to HTTPS while retaining the original HTTP method, including POST. The preview shows the method at the HTTPS endpoint, or 'http' if the request was not upgraded. |
| Private Report Cache **New** | `private-report-cache` | Simulation (cache) | Let a user's browser reuse its report for 60 seconds. Prevent a shared cache from reusing the response at any age. |
| Reading Room Referrer **New** | `reading-room-referrer` | Simulation (referer); Tools: open | Send the full referrer to same-origin HTTPS pages, only the origin to other HTTPS sites, and no referrer on a downgrade to HTTP. |
| Session Cookie Policy **New** | `session-cookie-policy` | Simulation (cookie) | Configure the cookie so scripts cannot read it, plain HTTP cannot carry it, and even cross-site top-level navigation cannot send it. Preserve same-site HTTPS access. |

### Medium

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Claims and Service Boundary **New** | `claims-and-service-boundary` | Evidence findings; Tools: open, jwt | Open ticket.txt. Decode its token with the JWT reader. Compare the audience and issuer with the service register. Record the embedded audience and the service that should receive it. Decoding cannot authenticate a token. |
| Editor Approval Matrix **New** | `editor-approval-matrix` | Simulation (permissions) | Writers may read and edit drafts. Reviewers may read and approve them. Publishers may read and publish, with no draft editing or approval powers. |
| Embedded Hours Widget **New** | `embedded-hours-widget` | Simulation (frames) | Configure frame ancestors so the same-origin dashboard and https://partner.example can embed the widget. Prevent all other origins from embedding it. |
| Image Intake Gate **New** | `image-intake-gate` | Simulation (upload) | Accept PNG and JPEG files up to 256 KiB. Check the detected file signature against the claimed type and decline other extensions. The simulator supplies signature matches. |
| Partner CORS Desk **New** | `partner-cors-desk` | Simulation (cors) | Allow credentialed GET and PATCH from https://partner.example, including the X-Report-ID request header. Deny exports from other origins and deny DELETE. |
| Query Pattern | `query-pattern` | Log | — |
| Reflection Review | `reflection-review` | Http | — |
| Return Target Allowlist **New** | `return-target-allowlist` | Simulation (destination) | Allow local paths and HTTPS links to partner.example. Reject other external destinations. An external hostname list uses exact matches. |
| Script Source Policy | `script-source-policy` | Multiple Choice | — |
| Shared Kiosk Draft **New** | `shared-kiosk-draft` | Simulation (retention) | Keep unsent data for active use under 10 minutes, expire it at 10 minutes, and clear it immediately on logout. |
| Shift Session Window **New** | `shift-session-window` | Simulation (session) | End an idle session at 15 minutes. End every session at 480 minutes even when active. Do not interrupt normal active work before either boundary. |

### Hard

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Gateway Incident | `gateway-case` | Investigation | — |
| Gateway Trace Reconstruction **New** | `gateway-trace-reconstruction` | Evidence findings; Tools: open, search; 2 stages | Correlate the gateway request with the upstream operation and ledger record. Record the upstream operation ID and final ledger revision. Do not count retries twice. |
| Paired Login Audit **New** | `paired-login-audit` | Evidence findings; Tools: open, search; 2 stages | Correlate the step-up event to a session ID and then trace that session to the sensitive operation it authorised. Record the UTC timestamp of the operation. |
| Policy Regression Review **New** | `policy-regression-review` | Simulation (cache, cors); 2 stages | Restore credentialed GET from https://partner.example only. Independently let personal browsers reuse the response for exactly 30 seconds, while preventing shared cache reuse. |
| Request Trace Investigation | `request-trace` | Investigation | — |

## Cryptography (18)

### Easy

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Binary Sensor Frame **New** | `binary-sensor-frame` | Evidence findings; Tools: open, binary | Use the binary decoder to read the frame. Use the protocol note to report the zone and state word, not the raw bytes. |
| Caesar Dispatch | `caesar-dispatch` | Decoding | — |
| Encoded Dispatch | `encoded-dispatch` | Decoding | — |
| Museum Shift Proof **New** | `museum-shift-proof` | Evidence findings; Tools: open, caesar | Derive the shift from the known label, then decrypt the caption with the tool. Submit the shift as an integer and the full caption. |
| ROT13 Note | `rot13-note` | Decoding | — |
| Receipt Canonical Bytes **New** | `receipt-canonical-bytes` | Evidence findings; Tools: open, sha256 | Read the receipt specification and compute the SHA-256 digest of the canonical UTF-8 text. Submit the full digest. |

### Medium

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Base64 Transfer Receipt **New** | `base64-transfer-receipt` | Evidence findings; Tools: open, base64, sha256 | Decode the transport envelope, identify the bundle identifier and compute SHA-256 of the decoded text, including its internal line break and no trailing newline. |
| Hash Catalogue | `hash-catalog` | Multiple Choice | — |
| Hex Dispatch | `hex-dispatch` | Decoding | — |
| Radio CRC Audit **New** | `radio-crc-audit` | Evidence findings; Tools: open, crc32 | Use the recorded CRC-32 value to select the capture that survived intact. Submit its file name and the checksum you computed for the other capture. |
| Separator Fingerprint **New** | `separator-fingerprint` | Evidence findings; Tools: open, hex-file, hex | Use the hex view of packet.bin to find the byte separating the fields. Decode the hexadecimal copy to recover the segment name. Submit the separator's two lowercase hexadecimal digits and the segment. |
| Vigenère Provenance **New** | `vigenere-provenance` | Evidence findings; Tools: open, vigenere | Reconstruct the repeated-letter key from key-card.txt and decrypt the full label. Submit the recovered plaintext, including the spaces. |
| XOR Key Strip **New** | `xor-key-strip` | Evidence findings; Tools: open, xor | Use the key-strip order to join both key bytes, decode the hexadecimal capture, then submit the key and plaintext. |
| XOR Note | `xor-note` | Decoding | — |

### Hard

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Certificate Renewal Window **New** | `certificate-renewal-window` | Evidence findings; Tools: open, search; 2 stages | Inspect the exported certificate reports. Identify the only usable serial number at the handoff time, and record the served DNS name absent from the tempting wildcard candidate. Do not fetch certificates from the network. |
| Layered Dispatch | `layered-dispatch` | Investigation | — |
| Order Authentication **New** | `order-authentication` | Evidence findings; Tools: open, hmac; 2 stages | Use the HMAC tool and the exercise key to decide which copy matches the expected MAC. Record the accepted copy and its copy count. Use the exact message bytes. |
| Recovery Bundle | `recovery-bundle` | Terminal | — |

## Network Fundamentals (17)

### Easy

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| DNS Trail | `dns-trail` | Log | — |
| Field Station Connectivity **New** | `field-station-connectivity` | Simulation (ping); Tools: subnet | Give the workstation a free address on 192.0.2.0/27 and configure its gateway. It must reach the file server at 192.0.2.12 and the monitoring host at 198.51.100.40. The router is 192.0.2.1; addresses .2, .3 and .12 are occupied. |
| Private Route | `private-route` | Text | — |
| Service Map | `service-map` | Text | — |
| Tunnel MTU Budget **New** | `tunnel-mtu-budget` | Simulation (mtu) | Find the largest local MTU setting compatible with the path. Set it so the 1,372-byte payload succeeds but 1,373 bytes fails. Use 28 bytes of IPv4 and ICMP headers. |

### Medium

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Blocked Flows | `blocked-flows` | Log | — |
| Dispatch DNS Cutover **New** | `dispatch-dns-cutover` | Simulation (dns) | Resolve dispatch.example and relay.example to 192.0.2.52, with the dispatch alias following the relay's A record. Keep status.example at 192.0.2.15. Each row is 'name A address' or 'name CNAME target'. |
| Guest DHCP Pool **New** | `guest-dhcp-pool` | Simulation (dhcp); Tools: subnet | Choose an inclusive DHCP range inside 203.0.113.0/26 with at least 30 leases. Exclude static infrastructure .1, .2 and .62. |
| Studio Subnet Plan **New** | `studio-subnet-plan` | Simulation (subnet-plan); Tools: subnet | Allocate two non-overlapping IPv4 subnets inside 198.51.100.0/25. The edit studio needs at least 45 usable host addresses and the audio studio at least 18. |
| Subnet Boundary | `subnet-boundary` | Multiple Choice | — |
| TCP Reset Trail | `tcp-reset-trail` | Log | — |
| Warehouse Longest Prefix **New** | `warehouse-longest-prefix` | Simulation (route); Tools: subnet | Use west for the 203.0.113.0/24 warehouse network, scanners for 203.0.113.64/26, and uplink for everything outside the warehouse. Rows use 'CIDR interface'. |

### Hard

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Egress Case | `egress-case` | Investigation | — |
| Exhibit VLAN Repair **New** | `exhibit-vlan-repair` | Simulation (vlan); 2 stages | Assign the display port to VLAN 30 and the manager port to VLAN 90. Carry both on the inter-switch trunk while keeping guest VLAN 50 off that trunk. |
| Packet Capture Desk **New** | `packet-capture-desk` | Evidence findings; Tools: open, search; 2 stages | Correlate the DNS mapping and packet export. Record the first flow with SYN but no SYN-ACK for print.example and the service port receiving the unanswered requests. |
| Resolver Console | `resolver-console` | Terminal | — |
| Support Firewall Order **New** | `support-firewall-order` | Simulation (firewall); Tools: subnet | Allow TCP port 443 from the support subnet 192.0.2.0/28, except quarantined host 192.0.2.7. Deny other traffic. First match wins, with default deny. Each row is 'allow\|deny CIDR port'; use * for any port. |

## Digital Forensics (14)

### Easy

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| After-hours Access | `after-hours-access` | Log | — |
| Camera Metadata | `camera-metadata` | Forensics | — |
| File Signature | `file-signature` | Text | — |
| Signature Versus Suffix **New** | `signature-versus-suffix` | Evidence findings; Tools: open, hex-file | Use the hex viewer to identify the actual format of drawing.dat. Record the format and the first four signature bytes in unbroken hexadecimal. |

### Medium

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Browser Timeline | `browser-timeline` | Forensics | — |
| Checksum Drift | `checksum-drift` | Log | — |
| Erased Index | `erased-index` | Forensics | — |
| Missing Draft Index **New** | `missing-draft-index` | Evidence findings; Tools: open, search | Use the snapshots to locate the draft's original inode and find its surviving hard-link path. Record the inode number and full surviving path. |
| Photo Export Provenance **New** | `photo-export-provenance` | Evidence findings; Tools: open, search | Compare the export log and the prepared metadata reports. Enter the original asset ID and the original camera time including the recorded offset, in YYYY-MM-DDTHH:MM:SS±HH:MM format. |
| Seal Manifest Audit **New** | `seal-manifest-audit` | Evidence findings; Tools: open, sha256-file, hex-file | Find which working copy still matches the intake SHA-256 digest. Enter the matching file name and the digest you computed for the altered copy. |

### Hard

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Archive Case | `archive-case` | Investigation | — |
| Clock Offset Timeline **New** | `clock-offset-timeline` | Evidence findings; Tools: open, search; 2 stages | Translate the sensor's open event to UTC using the calibration note, then correlate it with the closest preceding authorised door access event. |
| Incident Chain | `incident-chain` | Investigation | — |
| Paired Ledger Recovery **New** | `paired-ledger-recovery` | Evidence findings; Tools: open, sha256-file, hex-file, hex; 2 stages | Identify the valid recovery image by its eight-byte magic header and SHA-256 manifest. Then recover the batch ID from the accepted image using the hex view and decoder. |

## OSINT Basics (11)

### Easy

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Event Timeline | `event-timeline` | Log | — |
| Public Image Note | `public-image-note` | Forensics | — |
| Public Profile Clue | `public-profile-clue` | Text | — |

### Medium

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Archive Notice Correction **New** | `archive-notice-correction` | Evidence findings; Tools: open, search | Find the event identifier in the archived notice. Compare the publisher's correction with the mirror, then report the revised room and local start time (HH:MM). |
| Domain Records | `domain-records` | Text | — |
| Schedule Conflict | `schedule-conflict` | Investigation | — |
| Source Corroboration | `source-corroboration` | Multiple Choice | — |

### Hard

| Lab | Slug | Interaction | Practical objective for new labs |
| --- | --- | --- | --- |
| Archive Terminal | `archive-terminal` | Terminal | — |
| Bulletin Integrity Trail **New** | `bulletin-integrity-trail` | Evidence findings; Tools: open, search, sha256-file; 2 stages | Locate the publisher's digest, hash both mirror files and identify the authentic copy. Report the revised service code printed inside that verified copy. |
| Fictional Cooperative Register **New** | `fictional-cooperative-register` | Evidence findings; Tools: open, search; 2 stages | Match the programme entry to the official training register using the public organisation number. Then use the archived domain change log to report its current website hostname. |
| Profile Cross-check | `profile-crosscheck` | Investigation | — |
