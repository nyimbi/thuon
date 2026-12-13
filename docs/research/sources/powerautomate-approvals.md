# powerautomate-approvals

- title: Power Automate approvals
- publisher: Microsoft
- url: https://learn.microsoft.com/en-us/power-automate/modern-approvals
- raw_sha256: ffaa2c4c26ce7370e1b04a7b3b252a671f701578864d49f2ed240a5d3e477a1e

## Passage 1
- locator: "body"

> To create an approval workflow, add the **Approvals - Start and wait for an approval** action to any flow. After you add this action, your flow can manage the approval of documents or processes. For example, you can create document approval flows that approve invoices, work orders, or sales quotations. You can also create process approval flows that approve vacation requests, overtime work, or travel plans.

## Passage 2
- locator: "Add an approval action"

> - Make sure you performed these procedures in this order: - In the designer below the - **Get my profile (V2)**card, select- **+**. - In the - **Add an action**search field, type- **approval**. - Under - **Standard approvals**, select the- **Start and wait for an approval**action. - In the - **Approval type**dropdown menu, select a value.- You can also create your own by selecting - **Enter custom value**. - In the - **Title**field, enter a title for the approval request. - In the - **Assigned to**field, enter the email address of the person who will approve the request.- This action sends the approval request to the email address in the - **Assigned to**field. - In the - **Details**field, describe the vacation request. You can include information such as the start date and end date from the person who requested vacation.- In this example, do the following steps: - Select the - **Details**field, and then select the lightning bolt icon. - Select the value for the person who requested the vacation. This inserts the value in the - **Details**field. - In the - **Details**field next to the value you just inserted, enter- *wants to go on vacation from*. - Select the lightning bolt icon, and then select the value for the start date of the vacation request. - In the - **Details**field next to the value you just inserted, enter- *until*. - Select the lightning bolt icon, and then select the value for the end date of the vacation request. - The - **Details**field should look similar to this example:- `<requestor>`wants to go on vacation from- `<start date>`until- `<end date>`.- (Optional) You can use Markdown to format the - **Details**field.

## Passage 3
- locator: "Create an approval flow"

> - Starts when someone creates a vacation request in a SharePoint Online list. - Adds the vacation request to the approval center, and then emails it to the approver. - Sends an email with the approver's decision to the person who requested vacation. - Updates the SharePoint Online list with the approver's decision comments.

## Claim

Power Automate approvals support sequential and parallel approver flows.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
