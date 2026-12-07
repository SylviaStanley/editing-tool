# Connect Facebook and Instagram (Meta)

Facebook Reels go to a **Facebook Page**. Instagram Reels go to an **Instagram Professional account
(Business or Creator) linked to that Page**. Clip & Ship uses **your own** Meta app; in Development mode it
works for you (and anyone you add as an app role) without App Review.

## 1. Prepare your accounts
1. You need a Facebook Page where you can create content.
2. Instagram app → Settings → **Account type and tools** → switch to **Professional**.
3. Link Instagram to the Page: Page settings → **Linked accounts → Instagram → Connect**.

## 2. Create a Meta app
1. Open <https://developers.facebook.com/apps> → **Create app**.
2. Use case: **Other** → app type **Business** (this enables **Facebook Login for Business**).
3. Add products: **Facebook Login for Business** and **Instagram** (Instagram API with Facebook Login).

## 3. Configure Facebook Login for Business
1. **Facebook Login for Business → Settings → Valid OAuth Redirect URIs**: add
   `http://localhost:8765/api/oauth/meta/callback` (copy it from Clip & Ship's Accounts window).
2. **Configurations → Create configuration** → token type **User access token** → permissions:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `business_management`,
   `instagram_basic`, `instagram_content_publish`. Save and copy the **Configuration ID**.

> Instagram can only receive a file from your computer through **Facebook Login for Business**
> (resumable upload). That's why the configuration ID matters.

## 4. Connect in Clip & Ship
1. **App settings → Basic**: copy the **App ID** and **App secret**.
2. **Publish → Accounts → Meta → Set up**: paste App ID, App secret and the Configuration ID → **Save**.
3. **Connect**, choose your Page (and its Instagram account) and allow everything requested.
   Clip & Ship lists the Page under Facebook and the Instagram account under Instagram.

## Limits Clip & Ship checks before upload
| | Facebook Reels | Instagram Reels |
|---|---|---|
| Length | 3 to 90 seconds | 3 seconds to 15 minutes |
| Shape | 9:16 recommended | 9:16 recommended, max 1920 px wide |
| Size | | up to 300 MB |
| Posts per 24 h (API) | 30 per Page | 100 |
| Audience | Public (Page posts are public) | Your profile's audience |

Both posts carry the AI-content label from your answer to the AI question (`is_ai_generated`).

## Troubleshooting
- "No Facebook Pages were shared": reconnect and tick your Page in the Meta dialog.
- Instagram missing: make sure it's Professional and linked to the Page, then reconnect.
- Token errors (code 190): click **Connect** again.
