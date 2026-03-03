# Setup Guide – WhatsApp Bot for Garden Tools Business

This guide walks you through setting up all the external services needed.

---

## 1. Meta WhatsApp Cloud API Setup

### Step 1: Create a Meta Business Account
1. Go to [business.facebook.com](https://business.facebook.com)
2. Click **"Create Account"**
3. Enter your business name, your name, and business email
4. Follow the verification steps

### Step 2: Create a Facebook Business Page
1. Go to [facebook.com/pages/create](https://www.facebook.com/pages/create)
2. Choose **"Business or Brand"**
3. Enter your company name (e.g., "Your Garden Tools Company")
4. Add a profile picture and cover photo
5. Fill in business details

### Step 3: Create a Meta Developer App
1. Go to [developers.facebook.com](https://developers.facebook.com)
2. Click **"My Apps"** → **"Create App"**
3. Select **"Business"** as the app type
4. Enter an app name (e.g., "Garden Tools WhatsApp Bot")
5. Select your Meta Business Account
6. Click **"Create App"**

### Step 4: Add WhatsApp to Your App
1. In your app dashboard, click **"Add Products"**
2. Find **"WhatsApp"** and click **"Set Up"**
3. You'll see a **test phone number** and a **temporary access token**
4. Note down:
   - **Phone Number ID** → put in `.env` as `WHATSAPP_PHONE_NUMBER_ID`
   - **WhatsApp Business Account ID** → put in `.env` as `WHATSAPP_BUSINESS_ACCOUNT_ID`
   - **Temporary Access Token** → put in `.env` as `WHATSAPP_API_TOKEN`

### Step 5: Set Up Webhook
1. In the WhatsApp section, go to **"Configuration"**
2. Click **"Edit"** next to Webhook
3. Enter:
   - **Callback URL**: `https://your-domain.com/webhook` (use ngrok URL during development)
   - **Verify Token**: `my_secret_verify_token_2024` (must match `.env` `WHATSAPP_VERIFY_TOKEN`)
4. Click **"Verify and Save"**
5. Subscribe to these webhook fields:
   - ✅ `messages`
   - ✅ `message_deliveries`
   - ✅ `message_reads`

### Step 6: Add a Test Phone Number
1. In the WhatsApp section, go to **"API Setup"**
2. Under "Send and receive messages", add your personal phone number as a test recipient
3. You'll receive a verification code via WhatsApp – enter it

### Step 7: Generate a Permanent Access Token
1. Go to **"Business Settings"** → **"System Users"**
2. Create a new system user (Admin role)
3. Click **"Generate New Token"**
4. Select your WhatsApp app
5. Grant these permissions:
   - `whatsapp_business_management`
   - `whatsapp_business_messaging`
6. Copy the token → put in `.env` as `WHATSAPP_API_TOKEN`

> ⚠️ The temporary token expires in 24 hours. Always use the permanent token for production.

### Step 8: Business Verification (for production)
1. Go to **"Business Settings"** → **"Security Center"**
2. Click **"Start Verification"**
3. Upload business documents (GST certificate, Udyam registration, etc.)
4. Verification takes 2-7 business days

---

## 2. Kimi 2.5 (Moonshot AI) API Setup

### Step 1: Create Account
1. Go to [platform.moonshot.cn](https://platform.moonshot.cn)
2. Sign up with your email or phone number
3. Verify your account

### Step 2: Get API Key
1. After login, go to **"API Keys"** section
2. Click **"Create New API Key"**
3. Copy the key → put in `.env` as `KIMI_API_KEY`

### Free Tier Limits
- **Model**: `moonshot-v1-128k` (128K context window)
- **Rate limit**: ~3 requests per minute on free tier
- **Daily limit**: Varies, typically 50-100 requests/day
- This is sufficient for a small-medium business

> 💡 If you hit rate limits, the bot will gracefully suggest contacting customer care.

---

## 3. Razorpay Setup

### Step 1: Create Account
1. Go to [razorpay.com](https://razorpay.com)
2. Click **"Sign Up"**
3. Enter business details

### Step 2: Complete KYC
1. Go to **"Account & Settings"** → **"Business Details"**
2. Upload:
   - PAN card
   - GST certificate (if applicable)
   - Bank account details
3. KYC approval takes 1-2 business days

### Step 3: Get API Keys
1. Go to **"Account & Settings"** → **"API Keys"**
2. Click **"Generate Key"**
3. Copy:
   - **Key ID** → put in `.env` as `RAZORPAY_KEY_ID`
   - **Key Secret** → put in `.env` as `RAZORPAY_KEY_SECRET`

> ⚠️ Use **Test Mode** keys during development. Switch to **Live Mode** for production.

### Step 4: Set Up Razorpay Webhook
1. Go to **"Account & Settings"** → **"Webhooks"**
2. Click **"Add New Webhook"**
3. Enter:
   - **Webhook URL**: `https://your-domain.com/razorpay-webhook`
   - **Secret**: Same as your `RAZORPAY_KEY_SECRET`
4. Select events:
   - ✅ `payment_link.paid`
5. Click **"Create Webhook"**

---

## 4. ngrok Setup (For Development)

ngrok creates a public URL that tunnels to your local server.

### Step 1: Install ngrok
1. Go to [ngrok.com](https://ngrok.com) and sign up (free)
2. Download ngrok for Windows
3. Extract to a folder (e.g., `C:\ngrok\`)
4. Open terminal and run:
   ```
   ngrok config add-authtoken YOUR_AUTH_TOKEN
   ```

### Step 2: Start Tunnel
```bash
ngrok http 8000
```

This gives you a URL like `https://abc123.ngrok-free.app`

### Step 3: Update Webhook URLs
- Meta WhatsApp webhook: `https://abc123.ngrok-free.app/webhook`
- Razorpay webhook: `https://abc123.ngrok-free.app/razorpay-webhook`
- Update `.env`: `WEBHOOK_URL=https://abc123.ngrok-free.app`

> ⚠️ The ngrok URL changes every time you restart (on free plan). Update the webhook URLs accordingly.

---

## 5. Prepare Your Data Files

### products.xlsx
The bot creates sample data on first run. Replace with your real products:

| Model No | Product Name | Category | Price | Stock | Description |
|----------|-------------|----------|-------|-------|-------------|
| GT-100 | Hand Pruner Pro | Pruning | 450 | 200 | Ergonomic hand pruner... |

### dealers.xlsx
Replace sample dealers with your real dealer network:

| Dealer Name | State | City | Address | Phone | Google Maps Link |
|-------------|-------|------|---------|-------|-----------------|
| Green Garden | Maharashtra | Mumbai | Shop 12... | +91-98765-00001 | https://maps.google.com/?q=... |

### catalog.pdf
Place your product catalog PDF at: `app/data/catalog.pdf`

### Product Manuals (optional)
Place PDF manuals in: `app/data/manuals/`
Name them by model number: `GT-100.pdf`, `GT-200.pdf`, etc.

---

## 6. Quick Checklist

- [ ] Meta Business Account created
- [ ] Facebook Business Page created
- [ ] Meta Developer App created with WhatsApp product
- [ ] WhatsApp webhook configured
- [ ] Permanent access token generated
- [ ] Kimi API key obtained
- [ ] Razorpay account created and KYC done
- [ ] Razorpay API keys obtained
- [ ] Razorpay webhook configured
- [ ] ngrok installed (for development)
- [ ] `.env` file filled with all values
- [ ] `products.xlsx` updated with real products
- [ ] `dealers.xlsx` updated with real dealers
- [ ] `catalog.pdf` placed in `app/data/`
- [ ] Product manual PDFs placed in `app/data/manuals/` (optional)
