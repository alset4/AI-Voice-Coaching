# LiveKit Workout Coach Agent

A voice-activated AI workout coach that guides users through their lifting sessions using LiveKit and Convex.

## Features

- **Voice Interaction**: Natural conversation with your AI workout coach
- **Smart Rest Timers**: Automatic rest period tracking with voice notifications
- **Performance Tracking**: Logs RPE, reps, and weight for each set
- **Progressive Goals**: Provides guidance based on last week's performance
- **Real-time Session Management**: Tracks workout progress through Convex database

## How it Works

1. **Call Initiation**: When a LiveKit call comes in, the agent loads the user's active workout session
2. **Exercise Loop**: For each exercise in the workout:
   - Starts rest timer based on the next set's rest period
   - Provides voice notification when rest time is complete
   - Gives performance-based guidance (e.g., "Last week you got 8 reps at 185 lbs, let's aim for 9 this week!")
   - Waits for user to complete the set
   - Collects RPE, reps, and weight data
   - Updates session progress and moves to next set
3. **Completion**: Celebrates workout completion when all exercises are finished

## Setup

1. **Install Dependencies**:
   ```bash
   python setup.py
   ```

2. **Environment Variables**:
   Make sure your `.env.local` file contains:
   ```
   NEXT_PUBLIC_CONVEX_URL=your_convex_url
   LIVEKIT_URL=your_livekit_url
   LIVEKIT_API_KEY=your_api_key
   LIVEKIT_API_SECRET=your_api_secret
   ```

3. **Run the Agent**:
   ```bash
   python workout_coach_agent.py dev
   ```

## Database Schema

The agent integrates with these Convex tables:

- **workoutSessions**: Tracks active workout sessions and progress
- **setHistory**: Logs individual set performance data
- **workouts**: Contains the workout templates with exercises and sets

## Agent Tools

The AI coach has access to these tools:

- `complete_set(rpe, repetitions, weight_pounds)`: Logs set completion data
- `get_next_set_info()`: Gets information about upcoming exercises
- `skip_rest_timer()`: Allows users to skip rest periods if ready early

## Usage Flow

1. Start a workout session in your app
2. Join the LiveKit call
3. The coach will greet you and provide guidance for your first set
4. After each set, tell the coach your RPE, reps, and weight
5. The coach automatically starts rest timers and guides you through the workout
6. Receive motivation and performance-based targets throughout

## Voice Commands

- "I just finished the set" - Triggers set completion flow
- "My RPE was 8, I got 10 reps at 135 pounds" - Logs set data
- "Skip the timer" or "I'm ready early" - Skips current rest timer
- "What's next?" - Gets information about upcoming exercises

## Integration

The agent communicates with your Convex backend to:
- Load active workout sessions
- Track exercise and set progress
- Log performance history
- Provide personalized guidance based on past performance