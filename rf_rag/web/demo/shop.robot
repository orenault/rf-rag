*** Settings ***
Resource    checkout.resource
Library    OrderTools

*** Test Cases ***
Guest checkout
    Complete checkout    105    BOOK-1
    Send Receipt    customer@example.org

Member checkout
    Complete checkout    106    BOOK-2
    Send Receipt    member@example.org

Cancel before payment
    Cancel checkout
