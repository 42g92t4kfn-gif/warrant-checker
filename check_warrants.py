import os
import requests
from bs4 import BeautifulSoup
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# Get env vars (set in GitHub secrets or locally)
first_name = os.getenv('SEARCH_FIRST_NAME', 'John')  # Default for testing
last_name = os.getenv('SEARCH_LAST_NAME', 'Doe')
smtp_user = os.getenv('SMTP_USER')
smtp_pass = os.getenv('SMTP_PASS')
recipient_email = os.getenv('RECIPIENT_EMAIL')

# OSCN search URL (statewide)
base_url = 'https://www.oscn.net/dockets/'
search_url = base_url + 'Results.aspx'

# Query params (db='all' for statewide)
params = {
    'db': 'all',
    'lname': last_name,
    'fname': first_name
}

# Send GET request
response = requests.get(search_url, params=params)

# Parse response
soup = BeautifulSoup(response.text, 'html.parser')

# Check for cases: Look for results table (adjust selector based on HTML; test locally)
results_table = soup.find('table', class_='caseCourtTable')  # Common class for results
no_cases = soup.find(text=lambda t: 'No cases found' in t if t else False)
cases = []
if results_table and not no_cases:
    rows = results_table.find_all('tr')[1:]  # Skip header
    for row in rows:
        cols = row.find_all('td')
        if len(cols) > 1:
            county = cols[0].text.strip()
            case_link = cols[1].find('a')
            if case_link:
                case_params = case_link['href'].split('?')[1]  # e.g., db=oklahoma&number=CF-2020-123
                cases.append(base_url + 'GetCaseInformation.aspx?' + case_params)

# Scan cases for warrants
alert_text = None
if cases:
    warrant_details = []
    for case_url in cases:
        case_resp = requests.get(case_url)
        case_soup = BeautifulSoup(case_resp.text, 'html.parser')
        docket_table = case_soup.find('table', class_='docketlist')  # Docket table
        if docket_table:
            docket_rows = docket_table.find_all('tr')
            issued_dates = []
            returned_dates = []
            for row in docket_rows:
                desc = row.find_all('td')[2].text.lower() if len(row.find_all('td')) > 2 else ''
                date = row.find_all('td')[0].text.strip()
                if 'warrant issued' in desc:
                    issued_dates.append(date)
                elif 'warrant returned' in desc or 'warrant served' in desc:
                    returned_dates.append(date)
            # Simple check: if more issued than returned, assume potential active warrant
            if len(issued_dates) > len(returned_dates):
                warrant_details.append(f"Potential active warrant in case: {case_url}")
    if warrant_details:
        alert_text = f"Potential warrant(s) found for {first_name} {last_name} (statewide OSCN):\n\n" + '\n'.join(warrant_details) + "\n\nVerify details on site."

# Send email if alert needed
if alert_text and smtp_user and smtp_pass and recipient_email:
    msg = MIMEMultipart()
    msg['From'] = smtp_user
    msg['To'] = recipient_email
    msg['Subject'] = f"Warrant Alert for {first_name} {last_name}"
    msg.attach(MIMEText(alert_text, 'plain'))

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_user, recipient_email, msg.as_string())
        server.quit()
        print("Alert email sent.")  # For logs
    except Exception as e:
        print(f"Email failed: {e}")
else:
    print("No warrants found or email config missing.")
