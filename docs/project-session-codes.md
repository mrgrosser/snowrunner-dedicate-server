# Project-issued world codes

The extension can redeem a project-issued code against its enrolled server over certificate-verified HTTPS. Each code selects one world in that server's database. The existing named-world routes retain their enrollment policy. Public and private here describe who can redeem the invitation.

| Operation | Endpoint | JSON request |
| --- | --- | --- |
| Issue | Admin `POST /api/codes/issue` | `world`, `access`, `player`, `ttl_seconds` |
| Revoke | Admin `POST /api/codes/revoke` | `code_id` from issuance |
| Redeem | Player `POST /world-session/code` | `code`, fresh 32-character lowercase hexadecimal `request_id` |

Use the existing authenticated admin HTTPS interface for issuance and revocation. A public invitation accepts any current enrollment with the code. Set `access` to `public` and `player` to JSON null. A private invitation requires the named player's enrollment at the time of issuance. Re-enrolling that player invalidates their old private invitations. Lifetimes range from 1 second to 7 days.

The issuance response contains `code`, `code_id`, `world`, `access`, and Unix `expires_at`. The code is displayed at issuance and stored as a digest. It consists of the prefix `SR-` and four groups of four base32 characters. Revocation or expiry immediately stops new redemptions. Use the existing disconnect or enrollment-revocation controls for active grants.

Clients can discover support in the authenticated world catalog through `project_session_codes_v1`. Use the normal enrollment headers for redemption. Idle clients receive a protocol-2 grant for the code's world. Connected clients supply both `X-Session` and `X-World`; switching requires a current managed title-screen heartbeat. An exact retry of an accepted request returns the original grant while the code and receipt remain valid. Requests for missing, expired, revoked and wrong-enrollment codes receive HTTP 404. A successful receipt contains the world ID, level, player ID, session and per-session UDP key. Handle the receipt as a credential.

Stock SnowRunner crossplay compatibility remains unverified. Use project codes in the project client's interface.
