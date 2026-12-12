BANGLADESH_DISTRICTS = [
    "Bagerhat","Bandarban","Barguna","Barishal","Bhola","Bogura","Brahmanbaria","Chandpur","Chapainawabganj",
    "Chattogram","Chuadanga","Comilla","Cox's Bazar","Dhaka","Dinajpur","Faridpur","Feni","Gaibandha","Gazipur",
    "Gopalganj","Habiganj","Jamalpur","Jashore","Jhalokati","Jhenaidah","Joypurhat","Khagrachari","Khulna",
    "Kishoreganj","Kurigram","Kushtia","Lakshmipur","Lalmonirhat","Madari pur".replace(" ",""),"Magura","Manikganj",
    "Meherpur","Moulvibazar","Munshiganj","Mymensingh","Naogaon","Narail","Narayanganj","Narsingdi","Natore",
    "Netrokona","Nilphamari","Noakhali","Pabna","Panchagarh","Patuakhali","Pirojpur","Rajbari","Rajshahi",
    "Rangamati","Rangpur","Satkhira","Shariatpur","Sherpur","Sirajganj","Sunamganj","Sylhet","Tangail",
    "Thakurgaon","Cumilla",
]
# De-duplicate preserving order (Cumilla/Comilla both appear in common lists)
_seen = set(); BANGLADESH_DISTRICTS = [d for d in BANGLADESH_DISTRICTS if not (d in _seen or _seen.add(d))]
DISTRICT_CHOICES = [(d, d) for d in BANGLADESH_DISTRICTS]
