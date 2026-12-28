import prompt
t=open("/home/user/wt/fx-out/r1/step2/CONTRACT.md",encoding="utf-8").read()
print("prompt in contract equals built:", prompt.SYSTEM in t, len(prompt.SYSTEM.encode()), "roles", len(prompt.THINGS))
