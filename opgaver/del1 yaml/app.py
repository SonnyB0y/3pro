import yaml

def read_yaml():
    with open("patient.yml") as yaml_file:
        yaml_data = yaml.safe_load(yaml_file)
        return yaml_data

d = {
    "first_name" : "Poul",
    "last_name" : "Madsen",
    "age" : 65,
    "blood_type" : "0+",
    "allergies" : "Nuts",
}

def write_yaml():
    data = read_yaml()
    patients_id = data.get("patients", {}).get("id")
    next_id = len(patients_id) + 1
    patients_id[next_id] = d
    with open("patient.yml", "w") as y:
        yaml.dump(data, y)
    return patients_id

print(write_yaml())