# Media Care 💊
### Smart Medication Management & Patient Monitoring System

## 📌 About The Project

Media Care is a Python-based medication management and patient monitoring system designed to help patients follow their medication schedules and allow caregivers to monitor their medication adherence.

The project consists of two separate desktop applications: a Patient Application and a Caregiver Application. Both applications work together through a shared backend and SQL database to provide an organized way to manage medications, track daily doses, and monitor patient health routines.

The main goal of Media Care is to reduce missed medication doses, improve medication adherence, and make it easier for caregivers to follow patients' medication routines.

## 🎯 Project Objectives

- Help patients remember their medication schedules.
- Reduce missed or delayed medication doses.
- Allow caregivers to manage and monitor patient medications.
- Track medication adherence and daily dose records.
- Provide useful reports and statistics about patient adherence.
- Improve communication and monitoring between patients and caregivers.

## 👥 Applications & Main Features

### 1. Patient Application

The Patient Application is designed to help patients manage and follow their daily medication schedules.

**Main Features:**

- View assigned medications and their details.
- Check daily medication schedules.
- Receive automatic reminders when it is time to take medication.
- Track daily doses and medication status.
- View upcoming medication times.
- Stay informed about their medication routine.

### 2. Caregiver Application

The Caregiver Application allows caregivers to manage patient medications and monitor whether patients follow their prescribed schedules.

**Main Features:**

- Manage patient medication information.
- Add and organize medications and prescriptions.
- Set medication schedules and dosage information.
- Monitor whether patients have taken their scheduled doses.
- Track missed and completed medication doses.
- Receive alerts when a patient repeatedly misses medication doses.
- Generate and view medication adherence statistics.
- Analyze patient adherence over the last 7 days.
- View the percentage of medication adherence.
- Monitor daily medication requirements and the number of scheduled pills.

## 🔔 Medication Reminders & Alerts

Media Care includes a medication reminder and monitoring system to help patients follow their schedules.

- Patients receive reminders when it is time to take their medication.
- Medication doses can be tracked as taken or missed.
- Caregivers can monitor missed doses.
- Alerts are generated when a patient misses medication three times, helping caregivers identify potential adherence problems.

## 📊 Patient Monitoring & Reports

The system provides caregivers with useful information about patient medication adherence.

**Monitoring Features:**

- Daily medication tracking.
- Missed-dose monitoring.
- Weekly adherence analysis.
- Medication adherence percentage.
- Daily dose summaries.
- Patient medication history.

These features help caregivers understand patient medication habits and identify situations that may require attention.

## 🏗️ System Architecture

The project is organized into three main components:

**1. Backend**
- Handles application logic and API operations.
- Manages database interactions.
- Handles medication scheduling and related operations.
- Provides shared services for both applications.

**2. Patient Desktop Application**
- Provides the patient interface.
- Displays medication information and schedules.
- Handles medication reminders and dose tracking.

**3. Caregiver Desktop Application**
- Provides the caregiver dashboard.
- Supports medication management and patient monitoring.
- Displays adherence information and reports.

## 🛠️ Technologies Used

- **Python:** Main programming language.
- **SQL:** Database management and data storage.
- **SQLite:** Database file used by the project.
- **REST API:** Communication between the desktop applications and backend.
- **Python Libraries:** Used for application functionality, scheduling, and interface development.

## 📂 Project Structure

```text
MediCare/
│
├── backend/
│   ├── database.py
│   ├── main.py
│   ├── scheduler.py
│   ├── schemas.py
│   ├── security.py
│   └── tests/
│
├── database/
│   ├── ERD.png
│   ├── ERD.svg
│   └── schema.sql
│
├── desktop/
│   ├── caregiver_app/
│   ├── patient_app/
│   ├── common/
│   ├── run_caregiver_app.py
│   └── run_patient_app.py
│
├── 1_install.bat
├── 2_demo_data.bat
├── 3_run_server.bat
├── 4_patient_app.bat
├── 5_caregiver_app.bat
│
├── requirements.txt
└── README.md
```

## 🚀 Installation & Running

The project includes batch files to simplify installation and execution on Windows.

1. Run `1_install.bat` to install the required dependencies.
2. Run `2_demo_data.bat` to prepare demo data.
3. Run `3_run_server.bat` to start the backend server.
4. Run `4_patient_app.bat` to launch the Patient Application.
5. Run `5_caregiver_app.bat` to launch the Caregiver Application.

Make sure the backend server is running before launching the desktop applications.

## 🗄️ Database Design

Media Care uses an SQL-based database to organize and store application information.

The database is responsible for managing the information required by the system, including patient records, medication details, schedules, and medication tracking.

The project also includes an Entity Relationship Diagram (ERD) to illustrate the database structure and relationships.

## 🧪 Testing

The project includes tests for backend API functionality and desktop application logic to help verify important application operations.

## 💡 Future Improvements

- Add more detailed medication analytics.
- Improve notification and reminder customization.
- Expand patient monitoring and reporting features.
- Enhance the user experience of both applications.
- Add more healthcare monitoring capabilities.

## 👩‍💻 Project Information

**Project Name:** Media Care

**Category:** Healthcare Technology / Medication Management

**Programming Language:** Python

**Database:** SQL / SQLite

**Applications:** Patient Application & Caregiver Application

---

*Media Care aims to make medication management easier, improve treatment adherence, and support better patient monitoring through technology.*
