*** Settings ***
Library    OrderTools    AS    Orders

*** Keywords ***
Complete checkout
    [Documentation]    Reserve an item and submit an order.
    [Arguments]    ${order}    ${sku}
    Orders.Check Stock    ${sku}
    Orders.Reserve Item    ${sku}
    Orders.Submit Order    ${order}

Cancel checkout
    Orders.Cancel Order    ${order}
