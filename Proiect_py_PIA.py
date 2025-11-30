#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <ArduinoJson.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>

// Numele serverului BLE
#define bleServerName "ANG_BLE"
bool deviceConnected = false; // Starea de conectare a dispozitivului
BLECharacteristic *pcharacteristic;

String teamId = "";                    // ID-ul echipei
const long connection_timeout = 15000; // timpul până la esuarea conexiunii
long startConnection = 0;

// UUID-urile pentru serviciu si caracteristică
#define SERVICE_UUID "f60cef1e-4ddf-4813-b228-9b29445e2407"
#define CHARACTERISTIC_UUID "a62d8949-478e-465b-969e-fcce05565953"

// Caracteristica pentru date
BLECharacteristic dataCharacteristic(CHARACTERISTIC_UUID);

// Caracteristica BLE cu proprietăți de citire, scriere si notificare
BLECharacteristic characteristic(
    CHARACTERISTIC_UUID,
    BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_NOTIFY);
BLEDescriptor *characteristicDescriptor = new BLEDescriptor(BLEUUID((uint16_t)0x2902));

// Configurarea callback-urilor onConnect si onDisconnect
class MyServerCallbacks : public BLEServerCallbacks
{
  void onConnect(BLEServer *pServer)
  {
    deviceConnected = true;
    Serial.println("Dispozitiv conectat");
  };
  void onDisconnect(BLEServer *pServer)
  {
    deviceConnected = false;
    Serial.println("Dispozitiv deconectat");
  }
};
void get_networks(BLECharacteristic *characteristic)
{
  const size_t CAPACITY = JSON_OBJECT_SIZE(4) + JSON_ARRAY_SIZE(8);
  DynamicJsonDocument Wifidoc(CAPACITY);

  Serial.println("Start scan");

  // Incepe scanarea retelelor WiFi
  int networksFound = WiFi.scanNetworks();

  Serial.println("Scan complete"); // Scanarea este completa

  if (networksFound == 0)
  {
    Serial.println("No networks found"); // Nicio retea gasita
  }
  else
  {
    Serial.printf("%d networks found\n", networksFound); // Numar de retele gasite
  }

  for (int i = 0; i < networksFound; i++)
  {
    Wifidoc["ssid"] = WiFi.SSID(i);                 // SSID-ul retelei
    Wifidoc["strength"] = WiFi.RSSI(i);             // Puterea semnalului (RSSI)
    Wifidoc["encryption"] = WiFi.encryptionType(i); // Tipul de criptare
    Wifidoc["teamId"] = teamId;

    // Serializarea documentului JSON intr-un string
    String output;
    serializeJson(Wifidoc, output);
    Serial.println(output); // Afiseaza JSON-ul serializat

    // Trimite stringul JSON prin BLE
    characteristic->setValue(output.c_str());
    characteristic->notify();

    delay(20); // Mica intarziere pentru a asigura notificarea caracteristicii
  }
}

void connect_wifi(BLECharacteristic *characteristic, String ssid, String password)
{
  // Deconecteaza de la orice retea WiFi anterioara
  WiFi.disconnect();
  // Asteapta 100 de milisecunde pentru a permite deconectarea
  delay(100);
  // Incepe conectarea la reteaua WiFi specificata
  WiFi.begin(ssid.c_str(), password.c_str());
  // Afiseaza mesajul de conectare la serial monitor
  Serial.println("Conectare la reteaua WiFi...");
  // Pornim cronometrul pentru a masura timpul de conectare
  startConnection = millis();

  // Astepta conectarea la retea pana la connection_timeout
  while (WiFi.status() != WL_CONNECTED)
  {
    Serial.print(".");
    delay(500);
    if (millis() - startConnection > connection_timeout)
    {
      break;
    }
  }

  // Calculeaza capacitatea necesara pentru documentul JSON
  const size_t CAPACITY = JSON_OBJECT_SIZE(4) + JSON_ARRAY_SIZE(8);
  // Creeaza un document JSON pentru stocarea informatiilor despre conexiune
  DynamicJsonDocument jdoc(CAPACITY);
  Serial.println();

  // Daca nu suntem conectati la retea WiFi
  if (WiFi.status() != WL_CONNECTED)
  {
    // Afiseaza mesajul de eroare in cazul esuarii conectarii
    Serial.println("Conexiune esuata");
    // Adauga informatii despre retea la documentul JSON
    jdoc["ssid"] = ssid;
    jdoc["connected"] = false;
    jdoc["teamId"] = teamId;
  }
  else
  {
    // Daca suntem conectati la retea WiFi
    // Adauga informatii despre retea la documentul JSON
    jdoc["ssid"] = ssid;
    jdoc["connected"] = true;
    jdoc["teamId"] = teamId;
    // Afiseaza mesajul de confirmare a conexiunii si adresele IP locale
    Serial.print("Conectat la reteaua: ");
    Serial.println(WiFi.SSID());
    Serial.print("Adresa IP locala: ");
    Serial.println(WiFi.localIP());
  }

  // Serializare document JSON intr-un sir de caractere
  String output;
  serializeJson(jdoc, output);
  Serial.println(output);

  // Seteaza valoarea si notifica caracteristica BLE
  characteristic->setValue(output.c_str());
  characteristic->notify();

  // Asteapta 20 de milisecunde pentru a evita supraincarcarea
  delay(20);
}

void get_data(BLECharacteristic *characteristic)
{
  // Afiseaza ID-ul echipei în consola seriala
  Serial.println(teamId);

  // Initializeaza o noua cerere HTTP
  HTTPClient http;
  String url = "http://proiectia.bogdanflorea.ro/api/marvel-api/characters";
  http.begin(url);
  http.setConnectTimeout(30000); // Seteaza timeout-ul pentru conectare la 30 de secunde
  http.setTimeout(30000);        // Setează timeout-ul pentru cerere la 30 de secunde

  // Trimite cererea GET
  int httpResponseCode = http.GET();
  if (httpResponseCode <= 0)
  {
    // Afiseaza codul de eroare în cazul unei cereri esuate
    Serial.print("Cod eroare: ");
    Serial.println(httpResponseCode);
  }
  else
  {
    // Afiseaza codul de raspuns HTTP în cazul unei cereri reusite
    Serial.print("Cod raspuns HTTP: ");
    Serial.println(httpResponseCode);

    // Obtine raspunsul HTTP sub forma de sir de caractere
    String payload = http.getString();

    // Creeaza un document JSON pentru stocarea raspunsului
    DynamicJsonDocument jsonDoc(6000);
    DeserializationError error = deserializeJson(jsonDoc, payload);
    if (error)
    {
      // Afiseaza eroarea în cazul unei esuari la deserializarea JSON-ului
      Serial.print("Deserializare JSON esuata: ");
      Serial.println(error.c_str());
    }
    else
    {
      // Parcurge fiecare obiect din array-ul JSON
      for (JsonObject data : jsonDoc.as<JsonArray>())
      {
        // Extrage informatiile despre personaj
        String characterId = data["id"].as<String>();
        String name = data["name"].as<String>();
        String thumbnailUrl = data["thumbnail"].as<String>();

        // Calculeaza capacitatea necesara pentru documentul JSON pentru trimitere
        const size_t CAPACITY = JSON_OBJECT_SIZE(4) + JSON_ARRAY_SIZE(30);
        // Creeaza un document JSON pentru informatiile despre personaj
        DynamicJsonDocument send_doc(CAPACITY);

        // Afiseaza ID-ul echipei în consola seriala
        Serial.println(teamId);

        // Adauga informatiile despre personaj la documentul JSON pentru trimitere
        send_doc["id"] = characterId;
        send_doc["name"] = name;
        send_doc["image"] = thumbnailUrl;
        send_doc["teamId"] = teamId;

        // Serializare document JSON într-un sir de caractere
        String output;
        serializeJson(send_doc, output);
        Serial.println(output);

        // Seteaza valoarea si notifica caracteristica BLE
        characteristic->setValue(output.c_str());
        characteristic->notify();
      }
    }
  }

  // Termină conexiunea HTTP
  http.end();
}

void get_details(BLECharacteristic *characteristic, String id)
{
  HTTPClient http;
  String url = "http://proiectia.bogdanflorea.ro/api/marvel-api/character?id=" + id;
  http.begin(url);
  http.setConnectTimeout(30000);     // Seteaza timeout-ul pentru conexiune la 30 de secunde
  http.setTimeout(30000);            // Seteaza timeout-ul pentru cerere la 30 de secunde
  int httpResponseCode = http.GET(); // Trimite cererea GET către URL
  if (httpResponseCode <= 0)
  {
    Serial.print("Error code: "); // Afiseaza codul de eroare
    Serial.println(httpResponseCode);
  }
  else
  {
    Serial.print("HTTP Response code: "); // Afiseaza codul de raspuns HTTP
    Serial.println(httpResponseCode);
    String payload = http.getString(); // Obtine raspunsul HTTP sub forma de sir de caractere

    // Calculează capacitatea necesară pentru documentul JSON
    const size_t CAPACITY = JSON_OBJECT_SIZE(60) + JSON_ARRAY_SIZE(60);

    DynamicJsonDocument jsonDoc(CAPACITY);
    DeserializationError error = deserializeJson(jsonDoc, payload); // Deserializare JSON

    if (error)
    {
      Serial.print("JSON deserialization failed: "); // Afiseaza eroarea în cazul esuarii deserializarii JSON
      Serial.println(error.c_str());
    }
    else
    {
      DynamicJsonDocument send_doc(CAPACITY);      // Documentul JSON pentru trimitere
      send_doc["id"] = id;                         // ID-ul caracterului
      send_doc["name"] = jsonDoc["name"];          // Numele caracterului
      send_doc["image"] = jsonDoc["thumbnail"];    // Imaginea caracterului
      String description = jsonDoc["description"]; // Descrierea caracterului
      String add = "Descriere: ";                  // Text aditional pentru descriere
      if (description.length() > 0)
      {
        add += description + "\n"; // Daca exista descriere, adauga-o la textul aditional
      }
      else
      {
        add += "Fara descriere!\n"; // Daca nu exista descriere, se adauga un mesaj corespunzator
      }

      // Adauga toate numele comicurilor
      add += "Numele comicurilor:\n";
      JsonArray comicsArray = jsonDoc["comics"]["items"];
      if (comicsArray.size() > 0)
      {
        int count = 1;
        for (JsonVariant comic : comicsArray)
        {
          if (count >= 4)
            break;
          String countString = String(count);
          add += "Nume comic " + countString + " : " + comic["name"].as<String>() + '\n';
          count++;
        }
      }
      else
      {
        add += "Nu sunt comicuri disponibile\n";
      }

      // Adauga numele primei povesti, dacă există
      add += "Nume poveste: ";
      JsonArray storiesArray = jsonDoc["stories"]["items"];
      if (storiesArray.size() > 0)
      {
        add += storiesArray[0]["name"].as<String>();
      }
      else
      {
        add += "Nicio poveste disponibilă";
      }

      // Adauga descrierea la documentul JSON pentru trimitere
      send_doc["description"] = add;
      send_doc["teamId"] = teamId;

      // Serializare document JSON într-un sir de caractere
      String output;
      serializeJson(send_doc, output);
      Serial.println(output);

      // Seteaza valoarea si notifică caracteristica BLE
      characteristic->setValue(output.c_str());
      characteristic->notify();
    }
  }
  http.end(); // Termina conexiunea HTTP
}

class CharacteristicsCallbacks : public BLECharacteristicCallbacks
{
  void onWrite(BLECharacteristic *pcharacteristic)
  {
    // Obtine valoarea scrisa în caracteristica
    std::string value = pcharacteristic->getValue();

    if (value.length() > 0)
    {
      // Parsarea cererii JSON primite
      DynamicJsonDocument reqDoc(15000);
      DeserializationError error = deserializeJson(reqDoc, value.c_str());

      if (error)
      {
        // Afiaeaza eroarea de parsare JSON
        Serial.print("Eroare parsare JSON: ");
        Serial.println(error.c_str());
        return;
      }

      // Extrage obiectul JSON din document
      JsonObject reqobj = reqDoc.as<JsonObject>();
      // Extrage airul JSON din document
      String data = reqDoc.as<String>();
      // Extrage acțiunea din cerere
      String action = reqobj["action"].as<String>();

      Serial.println(data);

      // Verifica actiunea ai executa operatia corespunzatoare
      if (action == "getNetworks")
      {
        // Extrage ID-ul echipei din cerere
        teamId = reqobj["teamId"].as<String>();
        // Execută funcția pentru a obține rețelele disponibile
        get_networks(pcharacteristic);
      }
      else if (action == "connect")
      {
        // Extrage SSID-ul ai parola din cerere
        String ssid_1 = reqobj["ssid"].as<String>();
        String pass = reqobj["password"].as<String>();
        // Executa functia pentru a efectua conectarea la WiFi
        connect_wifi(pcharacteristic, ssid_1, pass);
      }
      else if (action == "getData")
      {
        // Afiaeaza ID-ul echipei în consola seriala
        Serial.println(teamId);
        // Executa functia pentru a obtine datele
        get_data(pcharacteristic);
      }
      else if (action == "getDetails")
      {
        // Extrage ID-ul personajului din cerere
        String idCharacter = reqobj["id"];
        // Executa functia pentru a obtine detaliile personajului
        get_details(pcharacteristic, idCharacter);
      }
      else
      {
        // Afiaeaza mesajul pentru o acțiune necunoscuta
        Serial.println("Acțiune necunoscuta");
      }
    }
  }
};

void setup()
{
  // Start serial communication
  Serial.begin(115200);

  // BEGIN DON'T CHANGE
  // Create the BLE Device
  BLEDevice::init(bleServerName);

  // Create the BLE Server
  BLEServer *pServer = BLEDevice::createServer();
  // Set server callbacks
  pServer->setCallbacks(new MyServerCallbacks());

  // Create the BLE Service
  BLEService *bleService = pServer->createService(SERVICE_UUID);

  // Create BLE characteristics and descriptors
  bleService->addCharacteristic(&characteristic);
  characteristic.addDescriptor(characteristicDescriptor);

  // Set characteristic callbacks
  characteristic.setCallbacks(new CharacteristicsCallbacks());

  // Start the service
  bleService->start();
  // Start advertising
  BLEAdvertising *pAdvertising = BLEDevice::getAdvertising();
  pAdvertising->addServiceUUID(SERVICE_UUID);
  pServer->getAdvertising()->start();
  Serial.println("Waiting a client connection to notify...");
  // END DON'T CHANGE
}

void loop() {}