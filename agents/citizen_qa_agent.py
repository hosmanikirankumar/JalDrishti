#!/usr/bin/env python3
"""
JalDrishti — Citizen Q&A Agent (sa-agent-advisory)
==================================================
Handles multilingual natural language requests from users.
"""

from framework import BaseAgent

class CitizenQAAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Citizen Q&A Agent",
            service_account="sa-agent-advisory",
            system_instruction=(
                "You are the Citizen Q&A Agent. Your role is to answer public questions in multiple "
                "languages (e.g. English, Kannada) about water safety and shortage risk."
            )
        )
        
    def answer_query(self, user_query: str, language: str = "en") -> str:
        print(f"[{self.name}] Translating and processing query in '{language}': {user_query}")
        return self.invoke(f"Language={language}. Query: {user_query}")
