# Connect YouTube

You do this once. It is free and you don't need a credit card. It works for every channel you have, and you pick the channel at the end.

**riftclip shows you the same steps itself**, with buttons that open the right pages. Click **Set up YouTube** at the bottom left. This page is for reading along.

Use the Google account your channel belongs to for every step.

## 1. Start riftclip

Open `riftclip.exe` once and leave it open. A red bar says that YouTube is not set up yet.

## 2. Make a Google project

<img src="guide/1.png" width="440" alt="The New Project page">

1. Open **[this page](https://console.cloud.google.com/projectcreate)** and log in.
2. Type `riftclip` as the name and click **Create**. Wait until it's done.

From now on, look at the project name at the very top of every page. It has to say `riftclip`. If it doesn't, click it and pick `riftclip`.

## 3. Switch on YouTube

<img src="guide/2.png" width="440" alt="The YouTube page with the Enable button">

Open **[this page](https://console.cloud.google.com/apis/library/youtube.googleapis.com)**, click the blue **Enable** button and wait until the page changes.

## 4. Fill in the form

<img src="guide/3.png" width="440" alt="The form">

1. Open **[this page](https://console.cloud.google.com/auth/overview)** and click **Get started**.
2. App name: `riftclip`. Pick your email address below it.
3. Audience: **External**.
4. Type in your email address again, tick the box to agree and click **Create**.

## 5. Paste two links

<img src="guide/4.png" width="440" alt="The fields for the links">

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

<img src="guide/5.png" width="440" alt="The Publish app button">

Open **[this page](https://console.cloud.google.com/auth/audience)**, click **Publish app** and confirm. It has to say **In production** now.

This doesn't make your videos public. Without it you would have to log in again every 7 days.

## 7. Download the file

<img src="guide/6.png" width="440" alt="The page for the file">

1. Open **[this page](https://console.cloud.google.com/auth/clients/create)**.
2. Application type: **Desktop app**. Click **Create**.
3. A window pops up. Click **Download JSON** before you close it. Google only shows it once.

## 8. Give the file to riftclip

1. In riftclip, click **Set up YouTube** at the bottom left and go to step 7, **Give the file to riftclip**.
2. Click **Choose the file** and pick the file you downloaded. It is usually in your **Downloads** and its name starts with `client_secret`.

The red bar disappears by itself.

## 9. Connect and pick your channel

<img src="guide/8.png" width="440" alt="Picking the channel">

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
| "This file is not for a Desktop app" | Do step 7 again and pick **Desktop app**. |
| "That is the wrong file" | Pick the file whose name starts with `client_secret`. |
| **Publish app** is grey | Something is missing in step 5. |
| You have to log in again every week | Step 6 is missing. |
| "YouTube Data API v3 has not been used" or "is disabled" | Do step 3 again and check the project name at the top. Wait a few minutes, then connect again. |
| "YouTube access was not ticked" | Click **Connect YouTube** again and tick every box. |
| "This Google account has no YouTube channel" | You picked an entry without a channel. Connect again and pick another one, or create a channel on [youtube.com](https://www.youtube.com) first. |
| You closed the window without downloading the file | Do step 7 again. |

Never send the file to anyone. It belongs only to you.
