# 🌿 WhatsApp Bot – Garden Tools Business

A production-ready WhatsApp bot for garden tools manufacturers to handle orders, product recommendations, dealer locator, AI-powered troubleshooting, and customer care – all via WhatsApp.

## Features

| # | Feature | Description |
|---|---------|-------------|
| 1 | 📦 **Order Tracking** | Customer sends order number → bot looks up Excel → replies with status |
| 2 | 🛒 **Buy Products** | Send PDF catalog → customer picks model + qty → Razorpay/COD → order saved |
| 3 | 🤖 **AI Product Advisor** | AI recommends best products based on customer's needs, garden size, budget |
| 4 | 🔧 **AI Troubleshooting** | AI reads product manuals and helps customers fix issues |
| 5 | 📍 **Dealer Locator** | Find nearest dealer by state and city |
| 6 | 📞 **Live Agent Handoff** | Connect customer to real human support |
| 7 | 🔔 **Admin Notifications** | Instant alerts for new orders + daily summary at 8 PM |
| 8 | ℹ️ **About Us** | Company info, address, working hours |

## Tech Stack

- **Backend**: Python 3.11+ / FastAPI
- **WhatsApp**: Meta Cloud API (free 1,000 conversations/month)
- **AI**: Kimi 2.5 (Moonshot AI – free tier, 128K context)
- **Payments**: Razorpay (UPI/Card/NetBanking) + Cash on Delivery
- **Data**: Excel files (openpyxl) with file-locking for concurrency
- **Scheduler**: APScheduler for daily reports

## Project Structure

```
whatsapp_bot/
├── app/
│   ├── main.py              # FastAPI app, webhook, message router
│   ├── config.py            # All configuration from .env
│   ├── state.py             # Conversation state manager
│   ├── whatsapp.py          # WhatsApp Cloud API messaging utilities
│   ├── handlers/
│   │   ├── menu.py          # Main menu & greeting
│   │   ├── order_track.py   # Order tracking
│   │   ├── buy_flow.py      # Product purchase flow
│   │   ├── payment.py       # Razorpay integration
│   │   ├── dealer_locator.py# Nearest dealer finder
│   │   ├── live_agent.py    # Human handoff
│   │   ├── product_advisor.py # AI product recommendations
│   │   ├── troubleshoot.py  # AI troubleshooting with manuals
│   │   ├── notifications.py # Admin alerts & daily summary
│   │   └── about_us.py      # Company info
│   ├── ai/
│   │   └── kimi_client.py   # Kimi 2.5 (Moonshot) API client
│   ├── excel/
│   │   ├── reader.py        # Thread-safe Excel reading
│   │   └── writer.py        # Thread-safe Excel writing
│   └── data/
│       ├── orders.xlsx       # Auto-created on first run
│       ├── products.xlsx     # Auto-created with sample data
│       ├── dealers.xlsx      # Auto-created with sample data
│       ├── catalog.pdf       # YOUR product catalog (place here)
│       └── manuals/          # YOUR product manual PDFs (place here)
├── .env                      # Your API keys (never commit this)
├── .env.example              # Template for .env
├── requirements.txt
├── setup_guide.md            # Detailed setup instructions
└── README.md
```

## Quick Start

### 1. Install Python 3.11+
Download from [python.org](https://www.python.org/downloads/)

### 2. Clone / navigate to the project
```bash
cd C:\Users\brahmteg.dua\Desktop\whatsapp_bot
```

### 3. Create virtual environment
```bash
python -m venv venv
venv\Scripts\activate
```

### 4. Install dependencies
```bash
pip install -r requirements.txt
```

### 5. Configure environment
Edit the `.env` file and fill in your API keys. See `setup_guide.md` for detailed instructions on obtaining each key.

### 6. Start the server
```bash
python -m app.main
```
The server starts at `http://0.0.0.0:8000`

### 7. Expose via ngrok (for development)
In a separate terminal:
```bash
ngrok http 8000
```
Copy the `https://` URL and set it as your webhook URL in Meta Developer Console.

### 8. Test
Send "Hi" to your WhatsApp Business test number. You should see the main menu.

## Configuration

All configuration is in `.env`. Key settings:

| Variable | Description |
|----------|-------------|
| `WHATSAPP_API_TOKEN` | Meta permanent access token |
| `WHATSAPP_PHONE_NUMBER_ID` | Your WhatsApp phone number ID |
| `WHATSAPP_VERIFY_TOKEN` | Custom string for webhook verification |
| `KIMI_API_KEY` | Moonshot AI API key |
| `RAZORPAY_KEY_ID` | Razorpay key ID |
| `RAZORPAY_KEY_SECRET` | Razorpay key secret |
| `ADMIN_PHONE_NUMBER` | Your phone (with country code, no +) |
| `CUSTOMER_CARE_PHONES` | Comma-separated agent phone numbers |

## Excel Data Files

The bot auto-creates sample Excel files on first run. Replace with your real data.

### orders.xlsx (auto-managed by bot)
| Column | Description |
|--------|-------------|
| Order No | Auto-generated (ORD-00001) |
| Customer Name | From buy flow |
| Phone | Customer's WhatsApp number |
| Model No | Product model |
| Qty | Quantity ordered |
| Amount | Total amount |
| Payment Mode | Online / COD |
| Payment Status | Pending / Paid / COD |
| Order Status | Received / Processing / Shipped / Delivered |

### products.xlsx (you maintain this)
| Column | Description |
|--------|-------------|
| Model No | Unique product code (e.g., GT-100) |
| Product Name | Display name |
| Category | Product category |
| Price | Unit price in INR |
| Stock | Available quantity |
| Description | Short description |

### dealers.xlsx (you maintain this)
| Column | Description |
|--------|-------------|
| Dealer Name | Business name |
| State | Indian state |
| City | City name |
| Address | Full address |
| Phone | Contact number |
| Google Maps Link | Maps URL for navigation |

## Production Deployment

### Option 1: VPS (Recommended – ₹300/month)
1. Get a VPS from DigitalOcean / Hostinger / AWS Lightsail
2. Install Python 3.11+
3. Clone the project
4. Set up a systemd service:
```ini
[Unit]
Description=WhatsApp Bot
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/whatsapp_bot
ExecStart=/home/ubuntu/whatsapp_bot/venv/bin/python -m app.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
5. Set up Nginx as reverse proxy
6. Get SSL certificate via Let's Encrypt
7. Point your domain to the VPS IP

### Option 2: Railway / Render (Free tier)
1. Push code to GitHub
2. Connect to Railway/Render
3. Set environment variables
4. Deploy

## Admin Commands

Agents/admins can send these commands via WhatsApp:

| Command | Description |
|---------|-------------|
| `#close 919876543210` | End live agent session for a customer |
| `#end 919876543210` | Same as #close |

## Estimated Monthly Cost

| Component | Cost |
|-----------|------|
| WhatsApp Cloud API | ₹0 (first 1,000 conversations) |
| Kimi 2.5 AI | ₹0 (free tier) |
| Razorpay | 2% per online transaction |
| VPS Hosting | ₹300-500 |
| **Total** | **₹300-500/month** |

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Webhook not receiving messages | Check ngrok is running, URL matches Meta console |
| "Forbidden" on webhook verify | Check `WHATSAPP_VERIFY_TOKEN` matches in Meta console and `.env` |
| Messages not sending | Check `WHATSAPP_API_TOKEN` is valid and not expired |
| Excel file locked | Close Excel if open on your PC, or restart the bot |
| Kimi AI not responding | Check `KIMI_API_KEY`, may have hit free tier rate limit |
| Razorpay link not generating | Check API keys, ensure KYC is complete |

## License

Private – for internal business use.
