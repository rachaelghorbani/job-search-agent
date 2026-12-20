import anthropic

MODEL = "claude-haiku-5-5"

client = anthropic.Anthropic()

response = client.messages.create(
    model=MODEL,
    max_tokens=2000,
    system="You are a practical, honest job search coach.",
    messages=[{"role": "user", "content": "Give me 3 tips for a 15 minute recruiter screen."}],
)

for block in response.content:
    if block.type == "text":
        print(block.text)

print(response.stop_reason)
print(response.usage)