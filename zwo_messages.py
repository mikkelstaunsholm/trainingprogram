"""On-screen messages for the Zwift workouts. Edit freely, then run build_plan.py. Keep each line under 100 characters."""

POOLS = {
    # ---- warm-up and cool-down
    'warm': [
        'Fan on? Bottle within reach? Towel? Good. Then nothing can stop you.',
        'Easy does it. The warm-up is free speed for later.',
        'Check: fan, bottle, towel, music. The four pillars of indoor training.',
        'Nobody ever regretted a proper warm-up. Spin it up gently.',
    ],
    'finish': [
        'Workout done! That was a proper session. Well done.',
        'Finished. You showed up and did the work - that is the whole secret.',
        'Done! One step closer to the front group on 11 April.',
        'That is it! Legs: tired. Rider: faster. Fair trade.',
        'Session complete. Chapeau!',
    ],
    # ---- during long efforts
    'form': [
        'Form check: shoulders down, hands light, jaw loose.',
        'Settle in. Smooth circles, quiet upper body.',
        'Find the rhythm. Breathe deep into the belly.',
        'Relax everything that is not pedalling.',
    ],
    'mid_tempo': [
        'Halfway. Steady diesel power. Nice.',
        'Half done. Short sentences only - if you can sing, push a bit.',
        'Halfway. This is the engine you will sit in the group with.',
    ],
    'mid_ss': [
        'Halfway. Comfortably hard is exactly right.',
        'Half done. This is where FTP gets built: steady, boring, effective.',
        'Halfway there and right on target. Keep it smooth.',
        'Half done. You are doing really well - same again.',
    ],
    'mid_thr': [
        'Halfway. It should feel hard now. That means it is working.',
        'Half done. Stay on the number, not above it.',
        'Halfway. Long breath out. You have got this one.',
        'Half done and still on target. That is strong riding.',
    ],
    'mid_vo2': [
        'Halfway. Breathing like a steam train = correct.',
        'Half done. Do not look at the clock. Just the next 10 seconds.',
        'Halfway. This is the bit that raises your ceiling.',
        'Half done. It hurts because it works. Stay on it!',
    ],
    'late': [
        'Three quarters done. Anyone can do the first half - this part counts.',
        'Now it matters. Hold the watts, relax the face.',
        'Legs are complaining? Noted. Overruled.',
        'This is exactly where you get faster. Stay with it.',
        'You are doing great. Do not give back a single watt now.',
    ],
    'lastmin': [
        'Last minute! Finish as strong as you started.',
        '60 seconds left. You are doing really well - hold it to the line.',
        'Final minute. Smooth and strong. Almost there.',
        'One minute to go. This one is in the bag - finish it properly.',
    ],
    'last30': [
        '30 seconds! Stay on it.',
        '30 s left. Do not let the power sag now.',
        'Half a minute. You can do anything for 30 seconds.',
        '30 s. Strong to the end - you have got this.',
    ],
    'short_end': [
        '20 seconds. Hold it!',
        '20 s left. All the way through.',
        'Almost there. Do not fade.',
        '20 s. Keep the legs turning!',
    ],
    # ---- between efforts
    'done': [
        'Great work. {d} down, {r} to go.',
        '{d} done, {r} left. That was right on target.',
        'Strong! {d} of {n} in the bag.',
        'Nicely done. {r} more like that.',
        'That is how it is done. {d} down, {r} to go.',
    ],
    'praise': [
        'Great work. Spin easy and let the heart rate drop.',
        'Well done. Shake out the legs, drink.',
        'That was solid. Breathe, recover, reset.',
        'Good one. Easy legs now - you earned it.',
    ],
    'set_done': [
        'That was the last one of the set. Excellent work.',
        'Set complete. That is money in the FTP bank.',
        'Done! Nobody saw that except you. It still counts.',
        'Last one done. That was real quality.',
    ],
    'day_done': [
        'That is the hard work done for today. Chapeau!',
        'Hard part over. You nailed it.',
        'All efforts done. That was a session to be proud of.',
    ],
    'last': [
        'LAST ONE. Make it your best.',
        'Final one. This is the rep that makes you faster.',
        'Last one! Everything you have left goes here.',
        'One more. Finish what you started.',
    ],
    'countdown': [
        'Next one in 10 s. Deep breath.',
        '10 seconds. Hands on the bars, here we go.',
        'Get ready. 10 s.',
        '10 s to go. You know what to do.',
    ],
    # ---- surges, over-unders, sprints
    'settle': [
        'Settle. Back on the wheel, breathe.',
        'Good. Now hold the pace - no easing off.',
        'That is race rhythm. Recover while riding.',
        'Nice jump. Stay low, stay smooth.',
        'In the race this is where others get dropped. Not you.',
        'Good legs. Find your breathing again.',
    ],
    'under': [
        'The under is your recovery. Yes, really.',
        'Calm breathing. Clear the legs while still working.',
        'Hold it steady. This is what makes you hard to drop.',
        'Stay just below the line. Smooth.',
    ],
    'over': [
        'OVER! Up you go. One minute.',
        'OVER. Push now, recover in the under.',
        'Over the top - 60 s of courage.',
        'OVER! Like closing a gap. Go.',
    ],
    'sprint_done': [
        'That was a sprint! Spin easy and recover fully.',
        'Boom. Legs back to easy, breathe.',
        'Good kick. That is your finish on 11 April.',
        'Nice. Full recovery now - the next one must be just as fast.',
    ],
    # ---- recoveries and easy riding
    'joke': [
        'Why can a bicycle not stand on its own? It is two-tired. You are not. Yet.',
        'N+1: the correct number of bikes is always one more than you own.',
        '"It never gets easier, you just go faster." - Greg LeMond',
        '"Shut up, legs!" - Jens Voigt',
        'Indoor training: all of the suffering, none of the scenery.',
        'The fan is your only tailwind today. Thank it.',
        'Somewhere a rival is on the sofa right now. Lovely.',
        'That puddle under the bike? That is called evidence.',
        'Your Zwift avatar never gets tired. Show-off.',
        'A flat road is just a hill that gave up.',
        'The sofa will still be there afterwards. It always is.',
        'Cycling: where you pay extra for a bike that weighs less than your lunch.',
        'Fun fact: nobody has ever said "I wish I had skipped that workout".',
        'No headwind, no rain, no potholes. Enjoy it - April will be different.',
    ],
    'tip': [
        'Drink. A few big sips now.',
        'Shoulders down, hands light.',
        'Check the fan. Cool rider = more watts.',
        'Wipe the sweat, sit tall for a moment, then back to it.',
    ],
    'eat': [
        'Long ride today: eat something now, 20-30 g of carbohydrate.',
        'Fuel check: a gel, a banana or a bar. The last part of the ride will thank you.',
        'Practise race fuelling: eat and drink while holding the pace.',
    ],
}
POOLS['tip_long'] = [x for pair in zip(POOLS['tip'], POOLS['eat'] + POOLS['eat'][:1]) for x in pair]
