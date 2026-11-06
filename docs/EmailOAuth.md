# Gmail and Outlook OAuth

The Connections screen supports OAuth authorization for Gmail and Outlook and encrypted refresh-token storage. It shows NOT_CONFIGURED until the operator provides client credentials. This is separate from logging into Job Agent.

Google:

1. Create a Web application OAuth client in your own Google project, enable Gmail API, and configure the consent screen/test users or complete provider verification as appropriate.
2. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in the server environment.
3. Register `FRONTEND_ORIGIN/api/connections/oauth/gmail/callback` as the exact redirect URI (for local development: `http://localhost:28778/api/connections/oauth/gmail/callback`).
4. Click Connect Gmail. Requested scopes are openid, email and gmail.send; inbox reading is not requested.

Microsoft:

1. Register an application with a Web redirect URI ending `/api/connections/oauth/outlook/callback`.
2. Set MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET and MICROSOFT_TENANT (common, organizations, consumers or the appropriate tenant identifier).
3. Requested delegated permissions are User.Read, Mail.Send and offline_access. Tenant consent policies still apply.
4. Click Connect Outlook and authorize the intended sending account.

The server uses an expiring, single-use state grant tied to the initiating browser and unrevoked session, with PKCE S256. Access and refresh tokens are encrypted and never returned to the browser. Disconnect deletes the local token; use the provider's connected-apps/consent settings to revoke authorization globally. Reconnection is needed after revocation/expiry if refresh cannot succeed.

Select SMTP, Gmail OAuth or Outlook OAuth when creating a draft. Send still requires explicit per-message authorization and an authorized business contact. Google returns a message ID; Microsoft Graph returns asynchronous acceptance. SENT means provider acceptance, not delivery/opening/reply verification. Unknown send outcomes require manual investigation to avoid duplicate mail.

Official references: [Google web-server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server), [Gmail sending](https://developers.google.com/workspace/gmail/api/guides/sending), [Microsoft Graph sendMail](https://learn.microsoft.com/en-us/graph/api/user-sendmail?view=graph-rest-1.0).

Automated tests use provider fixtures for state validation, replay rejection, encrypted token storage, refresh and send receipts. A live account authorization and delivery were not performed because no client credentials or sending authorization were supplied.
