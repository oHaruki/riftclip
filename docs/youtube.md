# Connect YouTube

You do this once. It is free and you don't need a credit card. It works for every channel you have, and you pick the channel at the end.

Use the Google account your channel belongs to for every step.

## 1. Start riftclip

Open `riftclip.exe` once and leave it open. A red bar says that a Google file is missing. That's the file you are about to get.

## 2. Make a Google project

1. Open **[this page](https://console.cloud.google.com/projectcreate)** and log in.
2. Type `riftclip` as the name and click **Create**. Wait until it's done.

From now on, look at the project name at the very top of every page. It has to say `riftclip`. If it doesn't, click it and pick `riftclip`.

## 3. Switch on YouTube

Open **[this page](https://console.cloud.google.com/apis/library/youtube.googleapis.com)**, click the blue **Enable** button and wait until the page changes.

## 4. Fill in the form

1. Open **[this page](https://console.cloud.google.com/auth/overview)** and click **Get started**.
2. App name: `riftclip`. Pick your email address below it.
3. Audience: **External**.
4. Type in your email address again, tick the box to agree and click **Create**.

## 5. Paste two links

1. Open **[this page](https://console.cloud.google.com/auth/branding)** and scroll to **App domain**.
2. Copy this into **Application home page**:
   ```
   https://github.com/oHaruki/riftclip
   ```
3. Copy this into **Application privacy policy link**:
   ```
   https://github.com/oHaruki/riftclip/blob/main/docs/privacy.md
   ```
4. Click **Add domain** and copy this into the new field:
   ```
   github.com
   ```
5. Click **Save**. Don't upload a logo.

## 6. Publish

Open **[this page](https://console.cloud.google.com/auth/audience)**, click **Publish app** and confirm. It has to say **In production** now.

This doesn't make your videos public. Without it you would have to log in again every 7 days.

## 7. Download the file

1. Open **[this page](https://console.cloud.google.com/auth/clients)** and click **Create client**.
2. Application type: **Desktop app**. Click **Create**.
3. A window pops up. Click **Download JSON** before you close it. Google only shows it once.

## 8. Give the file to riftclip

1. Press `Windows` + `R` on your keyboard. A small box opens.
2. Paste this into it and press Enter:
   ```
   %LOCALAPPDATA%\riftclip
   ```
3. A folder opens. Drag the file you downloaded into it. It is usually in your **Downloads** and its name starts with `client_secret`. Don't rename it.

The red bar in riftclip disappears by itself.

## 9. Connect and pick your channel

1. Click **Connect YouTube** in riftclip, at the bottom left.
2. Your browser opens. Pick your Google account, then **the channel your videos should go to**.
3. Google warns that it hasn't verified the app. That's normal, the app is your own. Click **Advanced**, then the link below it to go on.
4. Click **Continue**. If there are boxes, tick them first.
5. When it says "YouTube is connected", you're done. Close the tab.

Wrong channel? Click **Disconnect** in the settings under YouTube and connect again.

## 10. Allow long videos

YouTube only takes videos over 15 minutes from verified channels. Open **[youtube.com/verify](https://www.youtube.com/verify)** with the same channel and enter the code they send to your phone.

---

## It doesn't work

| What you see | What to do |
|---|---|
| The red bar doesn't go away | The file is in the wrong folder. Do step 8 again. |
| **Publish app** is grey | Something is missing in step 5. |
| You have to log in again every week | Step 6 is missing. |
| "YouTube Data API v3 has not been used" or "is disabled" | Do step 3 again and check the project name at the top. Wait a few minutes, then connect again. |
| "YouTube access was not ticked" | Click **Connect YouTube** again and tick every box. |
| "This Google account has no YouTube channel" | You picked an entry without a channel. Connect again and pick another one, or create a channel on [youtube.com](https://www.youtube.com) first. |
| You closed the window without downloading the file | Do step 7 again. |

Never send the file to anyone. It belongs only to you.
