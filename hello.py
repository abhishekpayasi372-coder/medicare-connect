name = input("Patient ka naam: ")

while True:
    try:
        age = int(input("Umar: "))
        break
    except ValueError:
        print("Sirf number likho, jaise 25")

print("Welcome", name, "- Apple Hospital")

if age < 18:
    print("Guardian ko saath laana hoga")
else:
    print("Aap appointment book kar sakte ho")