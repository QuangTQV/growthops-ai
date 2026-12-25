#!/bin/sh
# Tự nối Telegram, nạp workflow lần đầu và bật chúng. Sửa workflow trên giao diện sẽ không bị ghi đè.
set -e
if [ -n "$TELEGRAM_BOT_TOKEN" ]; then
  node -e 'require("fs").writeFileSync("/tmp/cred.json", JSON.stringify([{id:"growthopstelegram",name:"Telegram",type:"telegramApi",data:{accessToken:process.env.TELEGRAM_BOT_TOKEN}}]))'
  n8n import:credentials --input=/tmp/cred.json
  rm /tmp/cred.json
fi
if [ ! -f /home/node/.n8n/.growthops-imported ]; then
  n8n import:workflow --separate --input=/workflows
  touch /home/node/.n8n/.growthops-imported
fi
ids="adssync chatbot contentdraft"
if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
  ids="$ids dailyreport adsalert kocweekly"
fi
for id in $ids; do n8n update:workflow --id="$id" --active=true; done
exec n8n start
