"""División territorial española a partir de NUTS 2024 e INE."""


COMMUNITIES = {
    "ES11": "Galicia", "ES12": "Principado de Asturias", "ES13": "Cantabria",
    "ES21": "País Vasco", "ES22": "Comunidad Foral de Navarra", "ES23": "La Rioja",
    "ES24": "Aragón", "ES30": "Comunidad de Madrid", "ES41": "Castilla y León",
    "ES42": "Castilla-La Mancha", "ES43": "Extremadura", "ES51": "Cataluña",
    "ES52": "Comunitat Valenciana", "ES53": "Illes Balears", "ES61": "Andalucía",
    "ES62": "Región de Murcia", "ES63": "Ceuta", "ES64": "Melilla", "ES70": "Canarias",
}

# El identificador de selección es NUTS cuando la provincia coincide con esa unidad.
PROVINCES = {
    "ES111": ("A Coruña", ("ES111",)), "ES112": ("Lugo", ("ES112",)),
    "ES113": ("Ourense", ("ES113",)), "ES114": ("Pontevedra", ("ES114",)),
    "ES120": ("Asturias", ("ES120", "ES12")), "ES130": ("Cantabria", ("ES130", "ES13")),
    "ES211": ("Araba/Álava", ("ES211",)), "ES212": ("Gipuzkoa", ("ES212",)),
    "ES213": ("Bizkaia", ("ES213",)), "ES220": ("Navarra", ("ES220", "ES22")),
    "ES230": ("La Rioja", ("ES230", "ES23")), "ES241": ("Huesca", ("ES241",)),
    "ES242": ("Teruel", ("ES242",)), "ES243": ("Zaragoza", ("ES243",)),
    "ES300": ("Madrid", ("ES300", "ES30")), "ES411": ("Ávila", ("ES411",)),
    "ES412": ("Burgos", ("ES412",)), "ES413": ("León", ("ES413",)),
    "ES414": ("Palencia", ("ES414",)), "ES415": ("Salamanca", ("ES415",)),
    "ES416": ("Segovia", ("ES416",)), "ES417": ("Soria", ("ES417",)),
    "ES418": ("Valladolid", ("ES418",)), "ES419": ("Zamora", ("ES419",)),
    "ES421": ("Albacete", ("ES421",)), "ES422": ("Ciudad Real", ("ES422",)),
    "ES423": ("Cuenca", ("ES423",)), "ES424": ("Guadalajara", ("ES424",)),
    "ES425": ("Toledo", ("ES425",)), "ES431": ("Badajoz", ("ES431",)),
    "ES432": ("Cáceres", ("ES432",)), "ES511": ("Barcelona", ("ES511",)),
    "ES512": ("Girona", ("ES512",)), "ES513": ("Lleida", ("ES513",)),
    "ES514": ("Tarragona", ("ES514",)), "ES521": ("Alicante/Alacant", ("ES521",)),
    "ES522": ("Castellón/Castelló", ("ES522",)), "ES523": ("Valencia/València", ("ES523",)),
    "ES53": ("Illes Balears", ("ES53", "ES531", "ES532", "ES533")),
    "ES611": ("Almería", ("ES611",)), "ES612": ("Cádiz", ("ES612",)),
    "ES613": ("Córdoba", ("ES613",)), "ES614": ("Granada", ("ES614",)),
    "ES615": ("Huelva", ("ES615",)), "ES616": ("Jaén", ("ES616",)),
    "ES617": ("Málaga", ("ES617",)), "ES618": ("Sevilla", ("ES618",)),
    "ES620": ("Murcia", ("ES620", "ES62")), "ES630": ("Ceuta", ("ES630", "ES63")),
    "ES640": ("Melilla", ("ES640", "ES64")),
    "INE35": ("Las Palmas", ("ES704", "ES705", "ES708")),
    "INE38": ("Santa Cruz de Tenerife", ("ES703", "ES706", "ES707", "ES709")),
}

PROVINCE_BY_NUTS = {code: name for name, codes in PROVINCES.values() for code in codes}
