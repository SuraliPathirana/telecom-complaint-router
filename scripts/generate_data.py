"""Create data/complaints.csv. Every name, NIC, phone, email and account is invented."""
from __future__ import annotations

import csv
import random
from pathlib import Path

# Each line is one phrasing. The split keeps all copies of a phrasing on one side,
# so the test set only holds wordings that the model never saw.
ISSUES = {
    "billing": """my bill is much higher than last month
I was charged twice for the same package
there is an unknown charge on my monthly invoice
my payment was made but the bill still shows an outstanding balance
the late payment fee was added even though I paid on time
the invoice total does not match my package price
I was billed for roaming but I never travelled
my reload amount was deducted but the balance did not increase
a value added service is taking money from my balance every day
the discount I was offered is missing from my bill
I was charged for a package that I cancelled
my bill payment through the bank app is not updated
tax was calculated wrongly on my invoice
my prepaid balance reduces without any usage
I have not received my bill for this month
the monthly rental was charged after I closed the connection
data charges were added although I have an unlimited package
I paid extra by mistake and need the amount corrected on my account
the installment amount on my invoice is wrong
international call charges on my bill are incorrect
my credit limit was reached because of a wrong charge
the price of my package went up without any notice
the balance was deducted for a subscription I did not activate
I need an explanation of the charges on this invoice
this month's bill amount is far too high
the same package was deducted two times from my balance
I see a charge on my invoice that I do not recognise
I already paid but the invoice still says the amount is due
you added a late fee to my bill although the payment was on time
the total on my invoice is more than my package rental
roaming charges appear on my bill but I was in Sri Lanka
I reloaded 500 rupees and my balance is still zero
money is deducted from my balance daily for some subscription
the promised discount was not applied to my invoice
I cancelled the package but I am still being charged for it
I paid the bill online and the payment is not showing
the tax amount on this bill looks incorrect
my balance is going down even when I do not use the phone
please send me the bill because I did not get an invoice
you are still charging rental for a closed connection
extra data charges appeared on my bill for no reason
I made a double payment by mistake for my last bill
the monthly installment was charged at the wrong amount
I was charged for overseas calls that I did not make
an incorrect charge used up my whole credit limit
you increased the package price on my bill without telling me
I never subscribed to this service but it was charged
please explain why these fees are on my bill""",
    "network": """there is no signal in my area since morning
mobile data is very slow every evening
calls drop after a few seconds
the 4G coverage inside my house is very weak
the internet connection keeps disconnecting
I cannot make or receive calls because there is no service
video streaming keeps buffering because the speed is low
the tower near my village seems to be down
voice quality is poor and the other person cannot hear me
5G coverage is not available although the map shows it
the network has been down after the heavy rain
download speed is far below the promised speed
my phone shows only emergency calls in this town
the signal disappears when I travel on the main road
the home broadband line has been offline for two days
there is an outage in our whole street
online games lag because of high latency
upload speed is almost zero at night
calls fail to connect during busy hours
the data connection stops working whenever it rains
network coverage at my office is very poor
the internet is slow even with full signal bars
text messages are delayed for hours because of weak coverage
the fibre connection loses speed every night
I have had no signal at home since yesterday
the internet speed is very slow at night
my calls keep dropping in the middle
4G signal is weak in every room of my house
my internet connection disconnects again and again
there is no service so I cannot call anyone
videos do not load because the data speed is too low
I think the tower in our area is not working
the call quality is bad and voices break up
your map shows 5G coverage but I only get 3G
we lost network coverage after the storm
the speed test shows a much lower download speed than promised
my phone displays no service in this area
I lose signal every time I drive along the highway
our broadband internet has been down since Monday
the whole neighbourhood has no connection because of an outage
latency is very high when I play games on mobile data
uploading files takes hours because the speed is poor
I cannot connect calls in the evening because the network is busy
the signal becomes weak every time there is rain
there is poor coverage inside my office building
full bars are shown but the internet speed is terrible
SMS arrive very late because the network is weak
our fibre internet becomes slow at night""",
    "sim_account": """my SIM card is blocked after wrong PUK attempts
I lost my phone and need a replacement SIM
I want to transfer ownership of my number to my brother
my new SIM is not activated yet
I need to change the address registered on my account
the self care app login is locked and I cannot reset it
I want to move my number from another operator
my registration details are wrong in your system
I need to convert my prepaid connection to postpaid
my number was disconnected because of registration documents
I want to upgrade my old SIM to an eSIM
the SIM replacement request is still pending
I cannot register my account in the app
please deactivate the second SIM under my name
the eSIM QR code was never sent to me
I need my PUK code to unlock the SIM
my number porting request was rejected
I want to update the email address on my profile
the name on my connection is spelled wrongly
I need to reactivate a number that expired
my SIM registration was not completed at the shop
I want to change my current package to another plan
the account profile shows someone else's old address
I need a new SIM in a smaller size
I entered the wrong PUK and now the SIM is locked
my phone was lost so please issue a replacement SIM
I need to change the owner of this number
I bought a new SIM yesterday and it is still not active
please update the address on my account
I am locked out of the self care app login
how can I port my number to your network from another operator
the registration details on my account are incorrect
I would like to switch from prepaid to postpaid
you disconnected my number and asked for registration documents again
I want to change my physical SIM to an eSIM
I requested a SIM replacement and it is not completed
the app does not let me register my account
I want to remove an extra SIM registered under my name
I did not receive the QR code to activate my eSIM
please give me the PUK so I can unlock my SIM
my request to port the number was refused
please change the email on my account profile
my name is misspelled in the registration
my number expired and I want to activate it again
the shop did not finish my SIM registration
I would like to move to a different package plan
my account profile still has an old address
my phone needs a nano SIM instead of this one""",
    "fraud": """someone called pretending to be your staff and asked for my OTP
I received a message with a suspicious link saying I won a prize
a SIM was registered with my ID without my knowledge
someone swapped my SIM and took money from my bank
a caller asked me to transfer money to claim a lottery
my number is being used to send scam messages
an unknown person took over my mobile wallet
I got a fake message that looks like it is from your company
a stranger tricked me into sharing my verification code
there is a connection under my identity that I never applied for
someone is impersonating me using my number
a scammer asked for my PIN to stop my line from being cut
unauthorised transfers were made from my mobile wallet
a fake agent collected my ID copy and I think it is a scam
I clicked a phishing link and now I fear my account is hacked
I keep getting fraud calls from foreign numbers
someone hacked my account and changed the password
a person claiming to be from customer care asked for my card details
my identity was stolen and used to open a connection
I was cheated by a caller who promised a free phone
I suspect my number was cloned by criminals
a fraudster used my number to borrow money from my contacts
scam callers are using your company name to ask for OTP codes
money was stolen from my wallet after a suspicious call
a caller who said he was from your company wanted my OTP
I got a prize message with a strange link and I think it is a scam
somebody registered a SIM using my ID without asking me
my SIM was swapped by a stranger and my bank money was taken
I was asked to transfer money to receive a lottery prize
scam messages are being sent from my number without my knowledge
someone else has taken control of my mobile wallet
a fake message using your company name was sent to me
I was tricked and gave my verification code to a stranger
an unknown connection was opened under my identity
a person is pretending to be me with my number
a scam caller threatened to cut my line unless I gave my PIN
there are transfers from my wallet that I did not authorise
a fake agent took a copy of my ID and disappeared
I opened a suspicious link and I think my account was hacked
unknown foreign numbers call me every day with scams
a hacker changed my account password without my knowledge
somebody pretending to be customer care wanted my card number
a criminal used my stolen identity to get a connection
a caller cheated me by promising a free phone for money
I think someone cloned my number for fraud
my contacts were asked for money by a scammer using my number
people are pretending to be your company and asking for OTP codes
after a suspicious call the money in my wallet was stolen""",
    "device": """the router lights are red and it does not turn on
my new phone bought from your shop does not charge
the router keeps restarting by itself
the handset screen went black within the warranty period
the wifi password on the router sticker does not work
my dongle is not detected by the laptop
the phone battery drains quickly since I bought it from you
the router overheats and switches off
I need the warranty repair for my handset
the set top box remote is not working
the power adapter of the router is broken
the handset I bought from your outlet has a faulty speaker
the wifi device does not start after the firmware update
I want to return a defective phone
the pocket wifi battery is swollen
my phone was sent for repair three weeks ago and is not returned
the router LAN ports are not working
the phone camera stopped working after one week
the router reset button is stuck
the headset that came with my phone is faulty
the touch screen of my handset does not respond
the repaired phone has the same hardware fault again
the smart watch I bought does not pair with my phone
the charger supplied with the device is damaged
my router does not turn on and shows a red light
the phone I bought at your shop is not charging
my router restarts by itself many times a day
the screen of my handset went black and it is under warranty
the password printed on the router sticker is not accepted
the laptop does not detect my dongle
the battery of my new phone drains very quickly
the router becomes very hot and turns off
please repair my handset under the warranty
the remote for the set top box stopped working
I need a new power adapter because the router adapter is broken
the speaker of the handset from your outlet is faulty
my wifi router does not start after a firmware update
the phone is defective and I want to return it
the battery in my pocket wifi is swollen
I gave my phone for repair and still have not got it back
none of the LAN ports on the router work
the camera on my new phone is not working
I cannot press the reset button on the router
the headset supplied with the phone does not work
my handset touch screen stopped responding
the same hardware fault came back after the phone repair
my smart watch will not pair with the phone
the device charger was damaged when I opened the box""",
}
# Unrelated context that makes routing harder, as real complaints often mix topics.
CONTEXT = ["", "", "", "", "I already checked my bill.", "My phone is quite new.", "The signal is fine.",
           "I also restarted the router.", "I use both SIM slots.", "I visited the shop last week.",
           "The app did not help.", "I use mobile data for work."]
OPENERS = ["Hello,", "Hi team,", "Dear Sir or Madam,", "", "Good morning,", "I am very disappointed."]
CLOSERS = ["Please help me.", "Kindly fix this soon.", "This is urgent.", "Please call me back.",
           "I have been a customer for years.", "What should I do?", ""]
FIRST = ["Nimal", "Kamala", "Sunil", "Dilani", "Farhan", "Tharushi", "Ruwan", "Meena", "Ashan", "Priya"]
LAST = ["Perera", "Silva", "Fernando", "Jayasinghe", "Rahman", "Selvam", "Bandara", "Wickrama"]


def typo(text: str, rng: random.Random) -> str:
    words = text.split()
    i = rng.randrange(len(words))
    if len(words[i]) > 4:
        j = rng.randrange(1, len(words[i]) - 2)
        w = words[i]
        words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def pii_sentence(name: str, rng: random.Random) -> str:
    return rng.choice([
        f"My name is {name} and my number is 07{rng.randint(0, 8)}{rng.randint(0, 9999999):07d}.",
        f"My NIC is {rng.randint(60, 99)}{rng.randint(0, 9999999):07d}V.",
        f"My NIC is {rng.randint(1960, 2004)}{rng.randint(0, 99999999):08d}.",
        f"You can email {name.split()[0].lower()}{rng.randint(1, 99)}@example.com.",
        f"My account is ACC-{rng.randint(0, 99999999):08d}.",
        "",
    ])


def generate(per_issue: int = 8, seed: int = 2026) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for team, block in ISSUES.items():
        for n, issue in enumerate(block.splitlines()):
            for _ in range(per_issue):
                name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                body = issue[0].upper() + issue[1:] + "."
                if rng.random() < 0.3:
                    body = typo(body, rng)
                parts = [rng.choice(OPENERS), body, rng.choice(CONTEXT), pii_sentence(name, rng), rng.choice(CLOSERS)]
                rows.append({"text": " ".join(p for p in parts if p), "team": team,
                             "group": f"{team}-{n}", "customer_name": name})
    # 2% wrong labels, because human labelling is never perfect
    for r in rows:
        if rng.random() < 0.02:
            r["team"] = rng.choice([t for t in ISSUES if t != r["team"]])
    rng.shuffle(rows)
    return rows


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data" / "complaints.csv"
    data = generate()
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["text", "team", "group", "customer_name"])
        w.writeheader()
        w.writerows(data)
    print(f"{len(data)} rows written to {out}")
