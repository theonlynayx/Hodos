# Security

Report potential vulnerabilities privately to the repository owner. Omit credentials, school footage, identifiers, and raw diagnostics from public issues.

The desktop engine boundary uses an IPv4 loopback bind, explicit webview origins, and an ephemeral session credential. Filesystem features require project-scoped access with path containment, link checks, and controlled native selection when implemented. Keep third-party checkpoint loading explicit, pin trusted sources, and record hashes. Treat Python and native dependencies as local executable code.

See [privacy and storage](docs/project/storage-privacy.md) and [the local engine threat model](docs/architecture/index.md).
