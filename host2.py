import asyncio
import json
from contextlib import AsyncExitStack
from typing import Any
import os
import traceback

from openai import OpenAI
from dotenv import load_dotenv

from client import MCPClient
import httpx

load_dotenv()


class ChatHost:
    def __init__(self):

        print("🚀 Initializing ChatHost...")

        self.mcp_clients: list[MCPClient] = [MCPClient("./weather_Israel.py")]

        self.tool_clients: dict[str, tuple[MCPClient, str]] = {}

        self.clients_connected = False

        self.exit_stack = AsyncExitStack()

        # For Netfree
        transport = httpx.HTTPTransport(verify=False)
        client = httpx.Client(transport=transport)

        self.openai = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), http_client=client)

        print("✅ OpenAI client initialized")

    async def connect_mcp_clients(self):

        print("\n🔌 Connecting MCP clients...")

        if self.clients_connected:
            print("ℹ️ MCP clients already connected")
            return

        for client in self.mcp_clients:

            print(f"➡️ Connecting client: {client.client_name}")

            if client.session is None:
                await client.connect_to_server()

            print(f"✅ Connected: {client.client_name}")

        if not self.mcp_clients:
            raise RuntimeError("No MCP clients are connected")

        self.clients_connected = True

        print("🎉 All MCP clients connected")

    async def get_available_tools(self) -> list[dict[str, Any]]:

        print("\n🧰 Loading available tools...")

        await self.connect_mcp_clients()

        self.tool_clients = {}

        available_tools: list[dict[str, Any]] = []

        for client in self.mcp_clients:

            if client.session is None:
                print(f"⚠️ MCP client {client.client_name} is not connected")
                continue

            print(f"📡 Fetching tools from {client.client_name}...")

            response = await client.session.list_tools()

            print(f"📦 Received {len(response.tools)} tools")

            for tool in response.tools:

                exposed_name = f"{client.client_name}__{tool.name}"

                self.tool_clients[exposed_name] = (client, tool.name)

                print(f"🛠️ Registered tool: {exposed_name}")

                available_tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": exposed_name,
                            "description": f"[{client.client_name}] {tool.description}",
                            "parameters": tool.inputSchema,
                        },
                    }
                )

        print(f"✅ Total tools available: {len(available_tools)}")

        return available_tools

    async def process_query(self, query: str) -> str:

        print("\n==============================")
        print(f"📥 User query: {query}")
        print("==============================")

        messages = [
            {
                "role": "system",
                "content": (
                    "If the user mentions Israeli cities in English, "
                    "convert them to Hebrew before calling tools."
                ),
            },
            {"role": "user", "content": query},
        ]

        available_tools = await self.get_available_tools()

        max_iterations = 10

        for iteration in range(max_iterations):

            print(f"\n🤖 OpenAI iteration #{iteration + 1}")

            response = self.openai.chat.completions.create(
                model="gpt-4.1-mini", messages=messages, tools=available_tools
            )

            message = response.choices[0].message

            print("📥 Response received from OpenAI")

            #
            # אם ה־LLM החזיר תשובה רגילה
            #
            if message.content:

                print("💬 Assistant response:")
                print(message.content)

            #
            # אם אין tool calls -> סיימנו
            #
            if not message.tool_calls:

                print("🏁 No more tool calls")

                return message.content or ""

            #
            # מוסיפים את הודעת האסיסטנט להיסטוריה
            #
            messages.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": [
                        {
                            "id": tool_call.id,
                            "type": "function",
                            "function": {
                                "name": tool_call.function.name,
                                "arguments": tool_call.function.arguments,
                            },
                        }
                        for tool_call in message.tool_calls
                    ],
                }
            )

            print(f"🔧 Tool calls requested: " f"{len(message.tool_calls)}")

            #
            # מריצים את כל ה-tools
            #
            for tool_call in message.tool_calls:

                tool_name = tool_call.function.name

                print(f"\n➡️ Tool requested: {tool_name}")

                #
                # Parsing arguments
                #
                try:

                    tool_args = json.loads(tool_call.function.arguments)

                except json.JSONDecodeError:

                    tool_args = {}

                print(f"📌 Tool args: {tool_args}")

                #
                # Tool validation
                #
                if tool_name not in self.tool_clients:

                    raise RuntimeError(f"Unknown tool requested: {tool_name}")

                client, original_tool_name = self.tool_clients[tool_name]

                print(f"⚙️ Executing tool: " f"{original_tool_name}")

                #
                # Execute MCP tool
                #
                try:

                    result = await client.session.call_tool(
                        original_tool_name, tool_args
                    )

                    tool_result = str(result.content)

                    print("✅ Tool execution successful")

                except Exception as e:

                    tool_result = f"Tool execution failed: {str(e)}"

                    print("❌ Tool execution failed")
                    print(e)

                print("📨 Tool result:")
                print(tool_result)

                #
                # מחזירים את תוצאת ה-tool ל־LLM
                #
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result,
                    }
                )

        #
        # אם נכנסנו ללולאה אינסופית
        #
        raise RuntimeError("Max iterations reached")

    async def chat_loop(self):

        print("\nMCP Client Started!")
        print("Type your queries or 'quit' to exit.")

        while True:

            try:

                query = input("\nQuery: ").strip()

                if query.lower() == "quit":
                    print("👋 Exiting chat...")
                    break

                response = await self.process_query(query)

                print("\n================ RESPONSE ================")
                print(response)
                print("=========================================\n")

            except Exception as e:

                print("\n❌ chat_loop Error:")
                traceback.print_exc()

    async def cleanup(self):

        print("\n🧹 Cleaning up resources...")

        for client in reversed(self.mcp_clients):
            await client.cleanup()

        await self.exit_stack.aclose()

        print("✅ Cleanup completed")


async def main():

    host = ChatHost()

    try:
        await host.chat_loop()

    finally:
        await host.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
