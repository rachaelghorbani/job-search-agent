import anthropic

MODEL = "claude-haiku-5-5"

SYSTEM_PROMPT = "You help me manage my job search. Be practical, honest and brief."

client = anthropic.Anthropic()

messages = []

while True:
    text = input("You: ")
    if text == "quit":
        break

    messages.append({"role": "user", "content": text})

    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=messages,
        cache_control={"type": "ephemeral"},
    )

    messages.append({"role": "assistant", "content": response.content})

    for block in response.content:
        if block.type == "text":
            print("Claude:", block.text)

    print(f"  [cache read: {response.usage.cache_read_input_tokens}, cache write: {response.usage.cache_creation_input_tokens}, new input: {response.usage.input_tokens}]")