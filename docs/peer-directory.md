# Public Axonic peer directory

The Django site serves `/network/` for people and `/api/network/v1/peers/` for clients. The intended canonical host is `axonic.qbared.com`. The existing host can continue serving privacy, identity links, and legacy routes during the migration.

The directory is an operator-published catalog of AoN endpoints. A listed endpoint is a candidate the client must authenticate. Availability and latency come from observed connections. Public listings contain operator-approved AoN addresses and capabilities. Message routing, push delivery, credits, and identity admission continue to belong to the network.

## Catalog format

```json
{
  "schema": "axonic-peer-directory-v1",
  "revision": 1,
  "issuedAt": 1796400000,
  "expiresAt": 1796486400,
  "peers": [
    {
      "name": "Example Neuron",
      "account": "axonic:1:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "endpoint": "wss://neuron.example.com/v2/axon",
      "capabilities": ["message-relay", "media-relay", "push"]
    }
  ]
}
```

The timestamps are integer Unix seconds. Use actual issuance and expiry times when signing. A catalog can be valid for up to seven days. Increment `revision` for each published change, including refreshes. List `push` only for an AoN approved to serve push recovery. An empty signed list explicitly withdraws all entries.

The API returns an envelope with `payload` and `signature`. Verify the lowercase hexadecimal Ed25519 signature over the exact UTF-8 bytes of the decoded `payload` string. Parse the payload after verification and reject expired catalogs and revisions older than the latest trusted revision. The directory signer vouches for the list. Each Axon handshake still verifies the advertised account independently.

## Publishing a catalog

1. Keep the Ed25519 private key in the operator's secure signing environment. The web service only needs the public key. Prepare the payload and run `python -m config.peer_directory payload.json --key /secure/path/signing-key.pem --output peers-next.json` in the backend virtual environment. The command prints the raw public key as lowercase hex.
2. Set `AXONIC_PEER_DIRECTORY_PUBLIC_KEY` to the printed public key. On a service without a volume, set `AXONIC_PEER_DIRECTORY_DOCUMENT` to the signed JSON document. For publication without restarting the web service, set `AXONIC_PEER_DIRECTORY_FILE` to a readable file on persistent storage and atomically rename each signed document over that file on the same filesystem. If configured, the file takes precedence over the environment document.
3. Confirm the API returns the signed catalog and the website renders the expected AoNs. The API caches a successful response for at most five minutes, capped by the document's remaining lifetime. Missing, expired, or invalid documents return HTTP 503 with `Cache-Control: no-store`.

The live status of an AoN is assessed independently of its presence in the directory.

## Staged AoN advertisements

The staging endpoint is an HTTPS POST to `/api/network/v1/advertisements/`. It is disabled until `AXONIC_PEER_ADVERTISEMENT_DB` is set to a persistent SQLite file, `AXONIC_PEER_ADVERTISEMENT_AUDIENCE` to the exact HTTPS origin, and `AXONIC_PEER_ADVERTISEMENT_ACCOUNTS` to a space-separated list of approved Axonic accounts. Use a separate database and audience for staging. Multiple workers on one host can use the same file. Keep the database with deployment state so replay protection survives restarts.

Production mounts the staging volume at `/var/lib/axonic-directory`. Configure `AXONIC_PEER_ADVERTISEMENT_DB=/var/lib/axonic-directory/advertisements.sqlite3`. On each AoN, `NEURON_DIRECTORY_ORIGIN` selects the directory and `NEURON_PUBLIC_PEER_ENDPOINT` sets its public WSS address. When its peer listener starts, the AoN stages an advertisement and logs the result. Restart the peer service after changing that endpoint. A staged advertisement records what the AoN announced at startup. Availability still requires a live connection check.

An AoN submits `root`, `endpoint`, `issuedAt` in Unix milliseconds, and `signature`. The AoN signs the compact JSON array `["axonic-peer-advertisement-v1", audience, account, endpoint, issuedAt]` with its existing root identity. The server derives the account from the root key, checks approval, and stores only the newest valid advertisement per account. An exact retry is idempotent.

Staged addresses do not appear in the public catalog until the operator reviews and signs a new revision. The signing command accepts `--staged /path/to/advertisements.sqlite3` to use the latest staged endpoint for each account already in the operator's payload. Review the resulting signed payload before publishing. AoNs can propose their own endpoints only. Operator policy determines which AoNs are listed and which capabilities are advertised.
