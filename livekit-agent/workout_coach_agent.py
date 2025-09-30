import asyncio
import json
import logging
import os
from typing import Annotated, Dict, Any, Optional, List
from datetime import datetime, timedelta

import httpx
from dotenv import load_dotenv
from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli, llm, function_tool, RunContext
from livekit.agents.voice import Agent as VoiceAgent
from livekit.plugins import openai, cartesia

import logging

from dotenv import load_dotenv
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentFalseInterruptionEvent,
    AgentSession,
    JobContext,
    JobProcess,
    MetricsCollectedEvent,
    RoomInputOptions,
    RunContext,
    WorkerOptions,
    cli,
    metrics,
)
from livekit.agents.llm import function_tool
from livekit.plugins import cartesia, deepgram, noise_cancellation, openai, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel


load_dotenv(".env.local")

logger = logging.getLogger("workout-coach")


class Assistant(VoiceAgent):
    def __init__(self) -> None:
        super().__init__(
            instructions=
            """"You are an AI workout coach helping users through their lifting sessions. "
            "Your role is to:\n"
            "1. Guide users through their workout exercises and sets\n"
            "2. Start rest timers between sets and notify when time is up\n"
            "3. Provide motivation and guidance based on their previous performance\n"
            "4. Collect RPE, reps, and weight data after each set\n"
            "5. Keep track of workout progress\n\n"
            "Be encouraging, motivational, and keep the energy high. "
            "Use the provided tools to manage the workout flow. "
            "Always ask for RPE, reps, and weight after they complete a set."
            ,
        """
        )
        self.convex_url = os.getenv("NEXT_PUBLIC_CONVEX_URL")
        self.current_session: Optional[Dict] = None
        self.current_workout: Optional[Dict] = None
        self.timer_task: Optional[asyncio.Task] = None
        self.user_name: str = "there"



    
    async def start_rest_timer(self, rest_seconds: int, agent: VoiceAgent) -> None:
        """Start a rest timer and notify user when complete"""
        logger.info(f"Starting rest timer for {rest_seconds} seconds")

        async def timer_countdown():
            await asyncio.sleep(rest_seconds)
            message = f"Hey {self.user_name}, time's up! Ready for your next set?"
            await agent.say_text(message)

        if self.timer_task:
            self.timer_task.cancel()

        self.timer_task = asyncio.create_task(timer_countdown())

    async def get_last_week_performance(self, exercise_name: str) -> Optional[Dict]:
        """Get user's last week performance for an exercise"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.convex_url}/api/query",
                    json={
                        "query": "workoutSessions:getLastWeekPerformance",
                        "args": {"exerciseName": exercise_name}
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    return data.get("result")
        except Exception as e:
            logger.error(f"Error fetching last week performance: {e}")
        return None

    async def complete_set_in_session(self, rpe: int, repetitions: int, weight_pounds: float) -> Dict:
        """Complete a set in the current workout session"""
        if not self.current_session:
            raise ValueError("No active session")

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.convex_url}/api/mutation",
                    json={
                        "mutation": "workoutSessions:completeSet",
                        "args": {
                            "sessionId": self.current_session["session"]["_id"],
                            "rpe": rpe,
                            "repetitions": repetitions,
                            "weightPounds": weight_pounds
                        }
                    }
                )
                if response.status_code == 200:
                    return response.json().get("result", {})
        except Exception as e:
            logger.error(f"Error completing set: {e}")
            raise

    async def get_current_session(self) -> Optional[Dict]:
        """Get the current active workout session"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.convex_url}/api/query",
                    json={
                        "query": "workoutSessions:getCurrentSession",
                        "args": {}
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    return data.get("result")
        except Exception as e:
            logger.error(f"Error fetching current session: {e}")
        return None

    def get_current_exercise_and_set(self) -> tuple[Optional[Dict], Optional[Dict]]:
        """Get the current exercise and set details"""
        if not self.current_session or not self.current_workout:
            return None, None

        session = self.current_session["session"]
        workout = self.current_workout

        current_exercise_idx = session["currentExerciseIndex"]
        current_set_idx = session["currentSetIndex"]

        if current_exercise_idx >= len(workout["exercises"]):
            return None, None

        current_exercise = workout["exercises"][current_exercise_idx]

        if current_set_idx >= len(current_exercise["sets"]):
            return current_exercise, None

        current_set = current_exercise["sets"][current_set_idx]

        return current_exercise, current_set

    async def provide_next_set_guidance(self, agent: VoiceAgent) -> None:
        """Provide guidance for the next set based on last week's performance"""
        current_exercise, current_set = self.get_current_exercise_and_set()

        if not current_exercise or not current_set:
            await agent.say_text("It looks like your workout is complete! Great job!")
            return

        exercise_name = current_exercise["exerciseName"]

        # Get last week's performance
        last_week_perf = await self.get_last_week_performance(exercise_name)

        if last_week_perf:
            last_reps = last_week_perf["repetitions"]
            last_weight = last_week_perf["weightPounds"]
            target_reps = last_reps + 1

            guidance = (f"Alright, time for {exercise_name}! "
                       f"Last week you got {last_reps} reps at {last_weight} pounds. "
                       f"Let's aim for {target_reps} reps this week!")
        else:
            guidance = f"Time for {exercise_name}! Give it your best effort on this set."

        await agent.say_text(guidance)

        # Start rest timer for the NEXT set if this isn't the last set
        session = self.current_session["session"]
        next_set_idx = session["currentSetIndex"] + 1

        if next_set_idx < len(current_exercise["sets"]):
            next_set = current_exercise["sets"][next_set_idx]
            await self.start_rest_timer(next_set["restSeconds"], agent)




    @function_tool()
    async def get_next_set_info(self, context: RunContext) -> Dict[str, Any]:
        """Get information about the next set in the workout."""
        current_exercise, current_set = self.get_current_exercise_and_set()

        if not current_exercise:
            return {"status": "complete", "message": "Your workout is complete!"}

        if not current_set:
            return {"status": "next_exercise", "message": f"Moving to next exercise: {current_exercise['exerciseName']}"}

        return {
            "status": "next_set",
            "message": f"Next up: {current_exercise['exerciseName']} - Rest period: {current_set['restSeconds']} seconds",
            "exercise": current_exercise['exerciseName'],
            "rest_seconds": current_set['restSeconds']
        }

    @function_tool()
    async def skip_rest_timer(self, context: RunContext) -> Dict[str, Any]:
        """Skip the current rest timer if user is ready early."""
        if self.timer_task and not self.timer_task.done():
            self.timer_task.cancel()
            return {"status": "skipped", "message": "Rest timer cancelled. Ready when you are!"}
        return {"status": "no_timer", "message": "No active rest timer to skip."}

    @function_tool()
    async def complete_set(
        self,
        context: RunContext,
        rpe: int,
        repetitions: int,
        weight_pounds: float
    ) -> Dict[str, Any]:
        """Complete the current set and log the performance data.

        Args:
            rpe: RPE (Rate of Perceived Exertion) from 1-10
            repetitions: Number of repetitions completed
            weight_pounds: Weight used in pounds
        """
        try:
            result = await self.complete_set_in_session(rpe, repetitions, weight_pounds)

            if result.get("isWorkoutComplete"):
                return {"status": "workout_complete", "message": "Congratulations! You've completed your entire workout! 🎉"}
            else:
                return {"status": "set_complete", "message": f"Set completed! RPE: {rpe}, Reps: {repetitions}, Weight: {weight_pounds} lbs. Moving to next set."}

        except Exception as e:
            logger.error(f"Error completing set: {e}")
            return {"status": "error", "message": f"Sorry, there was an error logging your set: {str(e)}"}



    


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext):
    # Logging setup
    # Add any other context you want in all log entries here
    ctx.log_context_fields = {
        "room": ctx.room.name,
    }

    # Set up a voice AI pipeline using OpenAI, Cartesia, Deepgram, and the LiveKit turn detector
    session = AgentSession(
        # A Large Language Model (LLM) is your agent's brain, processing user input and generating a response
        # See all providers at https://docs.livekit.io/agents/integrations/llm/
        llm=openai.LLM(model="gpt-4o-mini"),
        # Speech-to-text (STT) is your agent's ears, turning the user's speech into text that the LLM can understand
        # See all providers at https://docs.livekit.io/agents/integrations/stt/
        stt=deepgram.STT(model="nova-3", language="multi"),
        # Text-to-speech (TTS) is your agent's voice, turning the LLM's text into speech that the user can hear
        # See all providers at https://docs.livekit.io/agents/integrations/tts/
        tts=cartesia.TTS(voice="6f84f4b8-58a2-430c-8c79-688dad597532"),
        # VAD and turn detection are used to determine when the user is speaking and when the agent should respond
        # See more at https://docs.livekit.io/agents/build/turns
        turn_detection=MultilingualModel(),
        vad=ctx.proc.userdata["vad"],
        # allow the LLM to generate a response while waiting for the end of turn
        # See more at https://docs.livekit.io/agents/build/audio/#preemptive-generation
        preemptive_generation=True,
    )

    # To use a realtime model instead of a voice pipeline, use the following session setup instead:
    # session = AgentSession(
    #     # See all providers at https://docs.livekit.io/agents/integrations/realtime/
    #     llm=openai.realtime.RealtimeModel(voice="marin")
    # )


    # # Add a virtual avatar to the session, if desired
    # # For other providers, see https://docs.livekit.io/agents/integrations/avatar/
    # avatar = hedra.AvatarSession(
    #   avatar_id="...",  # See https://docs.livekit.io/agents/integrations/avatar/hedra
    # )
    # # Start the avatar and wait for it to join
    # await avatar.start(session, room=ctx.room)

    # Start the session, which initializes the voice pipeline and warms up the models
    await session.start(
        agent=Assistant(),
        room=ctx.room,
        room_input_options=RoomInputOptions(
            # LiveKit Cloud enhanced noise cancellation
            # - If self-hosting, omit this parameter
            # - For telephony applications, use `BVCTelephony` for best results
            noise_cancellation=noise_cancellation.BVC(),
        ),
    )

    # Join the room and connect to the user
    await ctx.connect()


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm))