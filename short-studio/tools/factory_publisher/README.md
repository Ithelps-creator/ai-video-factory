# Video Factory Publisher

Launch the loopback factory dashboard from a normal macOS Terminal.

```zsh
cd ~/short-studio && FACTORY_PORT=8766 python -u factory/server.py
```

Open `http://127.0.0.1:8766` and select **Publishing**. Port 8766 allows an existing generation dashboard on 8765 to stay running. Keep this process running for schedules. Publishing uses `.publisher/queue.sqlite3`, locked to one queue owner per Mac workspace. The queue contains account IDs, approved metadata, local file fingerprints and session state. The login Keychain holds OAuth tokens. Upload-session URLs are restricted to the private local database and are omitted from dashboard responses.

## Connect YouTube

1. In [Google Cloud Console](https://console.cloud.google.com/apis/library), enable **YouTube Data API v3** and **YouTube Analytics API** for a project you control. Configure the OAuth consent screen. Add the Google account that owns the intended channel to the test users if the app is in Testing.
2. Create an OAuth client with application type **Desktop app** and download its credentials JSON to a private folder. In [YouTube advanced account settings](https://www.youtube.com/account_advanced), copy the intended channel’s ID beginning with `UC`.
3. Run the command below, replacing the path and channel ID. Choose the intended account or Brand Account in the browser. The Terminal shows the resolved channel title and ID. Type `CONNECT` only if they match. The local browser callback uses OAuth state and PKCE. [Desktop OAuth documentation](https://developers.google.com/identity/protocols/oauth2/native-app)

```zsh
cd ~/short-studio && python -m tools.factory_publisher.connect youtube --client-file "$HOME/Downloads/your-desktop-client.json" --expect-channel UC_YOUR_CHANNEL_ID
```

The connector asks for upload, channel read and analytics read scopes. Reauthorize if Google expires or revokes the refresh token. Test projects and public distribution can have Google verification requirements. The queue checks effective visibility and upload processing after transfer. [YouTube upload and privacy documentation](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert)

## Connect Instagram

1. Use a professional Creator or Business Instagram account linked to a Facebook Page you control. Use a Meta app configured for **Facebook Login for Business** with the Instagram API. Assign the app tester or developer and Page roles as needed. Complete Page Publishing Authorization if Meta requires it. Access outside app roles may require Advanced Access and App Review.
2. Use your app in [Graph API Explorer](https://developers.facebook.com/tools/explorer/) or your Meta Business login flow to grant `pages_show_list`, `pages_read_engagement`, `instagram_basic` and `instagram_content_publish`. Add `instagram_manage_insights` for detailed metrics. Some Business Manager role assignments require additional permissions. Pick **the linked Page** and obtain its Page access token. For detailed Insights, obtain the authorized Facebook User token as well. Use longer-lived tokens where your account and app allow them.
3. Run the command below, replacing both identifiers. Paste tokens only into the hidden Terminal prompts. Type `CONNECT` after checking the resolved Instagram handle and ID. This does not upload anything. [Meta content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing) · [Instagram media insights](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media/insights)

```zsh
cd ~/short-studio && python -m tools.factory_publisher.connect instagram --page-id YOUR_FACEBOOK_PAGE_ID --expect @YOUR_PROFESSIONAL_HANDLE
```

The connector uses Meta’s documented direct resumable upload route and does not host local media on the public internet. It builds a separate delivery copy with the unchanged video stream, a fast-start MP4 container and AAC audio at 48 kHz and 128 kbps. The original stays untouched. Review any required native AI labels in Instagram before using API publication. The publishing endpoint used here does not expose a separate native AI-label field. Instagram cover offsets are supported. YouTube Shorts cover selection is not automated. [Instagram Reel media specifications and parameters](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)

## Private acceptance test and scheduling

1. On **Publishing**, open **What would happen if the Moon disappeared?** and preview the existing export. Keep YouTube visibility **Private**. Review the made-for-kids and altered/synthetic disclosures and save the metadata.
2. Select this export, uncheck Instagram, leave scheduling blank, and click **Approve selected exports**. Confirm the displayed channel ID. The queue records a private upload only after the official API reports the remote ID, intended channel, processing outcome and actual visibility. Verify that ID and visibility in YouTube Studio before testing any public workflow.
3. Instagram publication requires separate explicit approval. Review the connected handle, caption, cover and disclosures, select the Instagram destination, and approve visible sharing.
4. Turn on **Scheduling** explicitly to enable approved future dates. Times are in Asia/Kolkata. Turning it off holds scheduled work that has not begun. A batch approval applies to the selected deliverables only. An archived or experimental item requires its own additional approval. A timeout during a potentially completed upload triggers reconciliation against the same session or container. An ambiguous publish stops for review when remote confirmation cannot be established.

Analytics refreshes on request at most every six hours per video/platform. The worker also collects one eligible snapshot at a time between jobs, with at least a day between automatic snapshots for the same video. Missing metrics appear as **Unavailable**. Retention is approximate where YouTube supplies average percentage viewed. Reported metrics are platform-specific. Discovery only admits verified current exports, final artifacts with provenance, and the audited legacy episode paths. Reels and Shorts are checked against the publisher’s conservative short-form profile. [YouTube Shorts eligibility](https://support.google.com/youtube/answer/15424877) · [YouTube Analytics metrics](https://developers.google.com/youtube/analytics/metrics)

### Instagram stalled upload recovery

The queue retains the approved caption and existing Meta container. **Retry or reconcile** checks that container. It publishes only when Meta returns FINISHED and confirms the Reel through its media ID and permalink. An ambiguous publish goes through reconciliation. IN_PROGRESS triggers bounded polling. Uncertain uploads are not replaced or resumed from a guessed byte offset. The local diagnostics table retains sanitized Meta errors and the exact delivery file hash.

For targeted host recovery, the `tools.factory_publisher.recover_instagram` module accepts existing numeric container IDs, verifies the Keychain connection and approved destination, and claims the normal queue lock. Explicit recovery can reconcile an already-started container whose approval was scheduled. Unstarted jobs and normal queue scheduling retain their existing rules. If the dashboard owns the queue, use its existing reconcile controls. Recovery does not run a delivery encode or act on other jobs.

The dashboard checks whether the Page still exposes the expected Instagram account. For actual expiry checks, the optional Instagram connect flag `--token-health` stores an eligible same-app debug credential in Keychain and uses Meta's [token debugger](https://developers.facebook.com/docs/graph-api/reference/debug_token). A Page token with no scheduled expiry can still lose data access or be revoked. Dashboard warnings distinguish account reachability from verified expiry dates.

For longer-lived service authentication, evaluate [Meta system-user tokens](https://developers.facebook.com/docs/business-management-apis/system-users/install-apps-and-generate-tokens/) only if the business owns the app and can assign the Page and Instagram asset and required permissions to the system user. Test account and media permissions before switching. Keep the current Page connection until an alternative has been verified.
