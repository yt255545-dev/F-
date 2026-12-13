# Run once on your computer: pip install google-auth-oauthlib && python get_token.py
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    "client_secret.json", ["https://www.googleapis.com/auth/youtube.force-ssl"])
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("YT_CLIENT_ID =", creds.client_id)
print("YT_CLIENT_SECRET =", creds.client_secret)
print("YT_REFRESH_TOKEN =", creds.refresh_token)
