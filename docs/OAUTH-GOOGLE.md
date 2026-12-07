# Connect YouTube (Google OAuth)

Clip & Ship uploads to YouTube with **your own** Google Cloud project. This takes about 10 minutes, once.

## 1. Create a Google Cloud project
1. Open <https://console.cloud.google.com/> and sign in with the Google account that owns your YouTube channel.
2. Top bar → project picker → **New project** → name it `Clip and Ship` → **Create**.

## 2. Turn on the YouTube Data API v3
1. **APIs & Services → Library** → search **YouTube Data API v3** → **Enable**.

## 3. Set up the consent screen
1. **APIs & Services → OAuth consent screen** (called **Google Auth Platform** in newer consoles).
2. User type: **External** → fill in app name `Clip & Ship`, your email as support and developer contact.
3. **Scopes**: add `.../auth/youtube.upload` and `.../auth/youtube.readonly`.
4. **Test users** (Audience): add your own Google address.

> While the app is in **Testing**, Google expires the sign-in after about **7 days**. Clip & Ship then shows
> "Sign-in expired, reconnect" and you click **Connect** again. Publishing the app ("In production") removes this,
> but Google may ask for verification for the upload scope.

## 4. Create the OAuth client
1. **APIs & Services → Credentials → Create credentials → OAuth client ID**.
2. Application type: **Desktop app**. Name: `Clip & Ship`. → **Create**.
3. Copy the **Client ID** and **Client secret**.

Desktop clients accept the local redirect Clip & Ship uses (`http://127.0.0.1:8765/api/oauth/google/callback`)
without registering it. If Google ever reports `redirect_uri_mismatch`, create a **Web application** client
instead and add exactly the redirect URI shown in Clip & Ship's Accounts window.

## 5. Connect in Clip & Ship
1. **Publish → Accounts → Google (YouTube) → Set up**, paste the Client ID and secret → **Save**
   (they're stored in your system keychain).
2. Click **Connect**, sign in, allow access. The tab says "Connected" and Clip & Ship shows your channel.

## Notes
- Default visibility is **Private**. Do your first test upload as Private or Unlisted.
- Quota: a new Google project can upload about **100 videos per day**.
- Age restriction can't be set through the API. If you choose it, Clip & Ship links you to YouTube Studio after upload.
- To disconnect: **Accounts → Disconnect** (this also revokes Clip & Ship's access at Google).
