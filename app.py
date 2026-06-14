#!/usr/bin/env python3
"""
Slack Attendee Syncer Bot - Socket Mode Version
Runs continuously and responds to /sync-check slash command.
"""

import os
import sys
from dotenv import load_dotenv
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from pyairtable import Api
import threading


# Load environment variables
load_dotenv()

# Initialize Slack app with Socket Mode
app = App(token=os.getenv("SLACK_BOT_TOKEN"))


def load_config():
    """Load configuration from environment variables."""
    config = {
        'slack_bot_token': os.getenv('SLACK_BOT_TOKEN'),
        'slack_app_token': os.getenv('SLACK_APP_TOKEN'),
        'slack_channel_id': os.getenv('SLACK_CHANNEL_ID'),
        'admin_user_id': os.getenv('ADMIN_USER_ID'),
        'airtable_api_key': os.getenv('AIRTABLE_API_KEY'),
        'airtable_base_id': os.getenv('AIRTABLE_BASE_ID'),
        'airtable_table_name': os.getenv('AIRTABLE_TABLE_NAME'),
        'airtable_view_id': os.getenv('AIRTABLE_VIEW_ID'),
        'airtable_slack_id_column': os.getenv('AIRTABLE_SLACK_ID_COLUMN', 'Slack ID'),
        'admin_message_prefix': os.getenv('ADMIN_MESSAGE_PREFIX', 'Channel sync report:'),
    }
    
    # Validate required config
    required_keys = ['slack_bot_token', 'slack_channel_id', 'admin_user_id', 'airtable_api_key', 
                     'airtable_base_id', 'airtable_table_name']
    missing_keys = [key for key in required_keys if not config[key]]
    
    if missing_keys:
        print(f"Error: Missing required environment variables: {', '.join(missing_keys)}")
        print("Please check your .env file and ensure all required variables are set.")
        return None
    
    return config


def get_channel_members(client, channel_id):
    """Fetch all members of a Slack channel."""
    try:
        result = client.conversations_members(channel=channel_id)
        members = result['members']
        return set(members)
    except SlackApiError as e:
        print(f"Error fetching channel members: {e.response['error']}")
        raise


def get_airtable_slack_ids(config):
    """Fetch Slack IDs from Airtable."""
    try:
        api = Api(config['airtable_api_key'])
        table = api.table(config['airtable_base_id'], config['airtable_table_name'])
        
        # Fetch from specific view if specified, otherwise all records
        if config.get('airtable_view_id'):
            records = table.all(view=config['airtable_view_id'])
        else:
            records = table.all()
        slack_ids = set()
        
        for record in records:
            slack_id = record['fields'].get(config['airtable_slack_id_column'])
            if slack_id:
                # Handle if the field contains multiple IDs or just one
                if isinstance(slack_id, str):
                    slack_ids.add(slack_id.strip())
                elif isinstance(slack_id, list):
                    slack_ids.update([sid.strip() for sid in slack_id])
        
        return slack_ids
    except Exception as e:
        print(f"Error fetching Airtable data: {e}")
        raise


def send_dm(client, user_id, message):
    """Send a direct message to a user."""
    try:
        # Open a DM channel with the user
        response = client.conversations_open(users=[user_id])
        dm_channel_id = response['channel']['id']
        
        # Send the message
        client.chat_postMessage(channel=dm_channel_id, text=message)
        return True
    except SlackApiError as e:
        print(f"Error sending DM to {user_id}: {e.response['error']}")
        return False


def build_report_message(config, channel_members, airtable_ids, missing_from_channel, extra_in_channel):
    """Build the sync report message."""
    message_parts = [config['admin_message_prefix']]
    message_parts.append(f"\n\n*Channel Members:* {len(channel_members)}")
    message_parts.append(f"*Airtable Records:* {len(airtable_ids)}")
    message_parts.append(f"*Missing from Channel:* {len(missing_from_channel)}")
    message_parts.append(f"*Extra in Channel:* {len(extra_in_channel)}")
    
    if missing_from_channel:
        message_parts.append(f"\n\n*Users in Airtable but NOT in channel:*")
        for user_id in sorted(missing_from_channel):
            message_parts.append(f"• <@{user_id}>")
    
    if extra_in_channel:
        message_parts.append(f"\n\n*Users in channel but NOT in Airtable:*")
        for user_id in sorted(extra_in_channel):
            message_parts.append(f"• <@{user_id}>")
    
    if not missing_from_channel and not extra_in_channel:
        message_parts.append("\n\n✅ No mismatches found! All Airtable users are in the channel.")
    
    return "\n".join(message_parts)


def run_sync_check(respond=None):
    """Run the sync check and send report to admin."""
    config = load_config()
    if not config:
        error_msg = "Configuration error. Please check environment variables."
        if respond:
            respond(error_msg)
        return
    
    try:
        # Initialize Slack client
        slack_client = WebClient(token=config['slack_bot_token'])
        
        if respond:
            respond("🔄 Running sync check...")
        
        # Get channel members
        channel_members = get_channel_members(slack_client, config['slack_channel_id'])
        
        # Get Airtable Slack IDs
        airtable_ids = get_airtable_slack_ids(config)
        
        # Find mismatches
        missing_from_channel = airtable_ids - channel_members
        extra_in_channel = channel_members - airtable_ids
        
        # Build report
        report_message = build_report_message(
            config, channel_members, airtable_ids, 
            missing_from_channel, extra_in_channel
        )
        
        # Send to admin
        if send_dm(slack_client, config['admin_user_id'], report_message):
            success_msg = f"✅ Sync check complete! Report sent to <@{config['admin_user_id']}>"
            if respond:
                respond(success_msg)
            else:
                print(success_msg)
        else:
            error_msg = "❌ Failed to send report to admin"
            if respond:
                respond(error_msg)
            else:
                print(error_msg)
                
    except Exception as e:
        error_msg = f"❌ Error during sync check: {str(e)}"
        if respond:
            respond(error_msg)
        else:
            print(error_msg)


# Slash command handler
@app.command("/sofia-sync-attendee-channel")
def handle_sync_check(ack, respond, command):
    """Handle the /sync-check slash command."""
    # Acknowledge command request immediately
    ack()
    
    # Check if user is authorized (optional - you can restrict to admin only)
    config = load_config()
    if config and command['user_id'] != config['admin_user_id']:
        respond("⚠️ Only the admin can run this command.")
        return
    
    # Run sync check in background thread to avoid timeout
    thread = threading.Thread(target=run_sync_check, args=(respond,))
    thread.start()


def start_bot():
    """Start the bot in Socket Mode (runs continuously)."""
    config = load_config()
    if not config:
        print("❌ Cannot start bot due to configuration errors")
        sys.exit(1)
    
    if not config['slack_app_token']:
        print("❌ Error: SLACK_APP_TOKEN is required for Socket Mode")
        print("Please add your app-level token to the .env file")
        sys.exit(1)
    
    print("⚡️ Starting Slack bot in Socket Mode...")
    print("📡 Listening for /sync-check slash command")
    print("Press Ctrl+C to stop\n")
    
    # Start Socket Mode handler
    handler = SocketModeHandler(app, config['slack_app_token'])
    handler.start()


def run_manual_check():
    """Run a manual sync check (for cron jobs or direct execution)."""
    print("Starting manual sync check...")
    run_sync_check()
    print("Manual sync check completed!")


if __name__ == "__main__":
    # Check if running manual check or starting bot server
    if len(sys.argv) > 1 and sys.argv[1] == "--manual":
        run_manual_check()
    else:
        # Default: run in Socket Mode (continuously listening)
        start_bot()
