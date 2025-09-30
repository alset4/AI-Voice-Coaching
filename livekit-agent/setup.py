#!/usr/bin/env python3

import subprocess
import sys
import os

def install_requirements():
    """Install Python requirements"""
    print("Installing Python requirements...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])

def check_env():
    """Check if required environment variables are set"""
    from dotenv import load_dotenv
    load_dotenv(".env.local")

    required_vars = [
        "NEXT_PUBLIC_CONVEX_URL",
        "LIVEKIT_URL",
        "LIVEKIT_API_KEY",
        "LIVEKIT_API_SECRET"
    ]

    missing_vars = []
    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)

    if missing_vars:
        print(f"Missing required environment variables: {', '.join(missing_vars)}")
        print("Please check your .env.local file")
        return False

    return True

def main():
    print("Setting up LiveKit Workout Coach Agent...")

    try:
        install_requirements()

        if check_env():
            print("✅ Setup complete! Run the agent with:")
            print("python workout_coach_agent.py dev")
        else:
            print("❌ Setup incomplete - please fix environment variables")

    except Exception as e:
        print(f"❌ Setup failed: {e}")

if __name__ == "__main__":
    main()