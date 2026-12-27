# The shape of a test text (one JSON object per line, UTF-8, `ensure_ascii=False`)
{"id":"home-001","type":"villa","voice":"dialect|formal|list|form|typos|mixed","text":"…","facts":[…],"not_requests":[{"quote":"…","why":"the old house"}]}

`facts` holds EVERYTHING he asked for or ruled out that code can count or measure, once each. Every fact has `quote`: his own words copied exactly from `text` (short, holding the number).
| kind | fields |
|---|---|
| storeys | value = storeys at or above the street, the ground included; basement and roof annex are NOT counted («أرضي + 3» = 4) |
| basement, annex | state asked / ruled_out; value = how many, when said |
| plot | w (along the street when he says so), d ; or area |
| building | w, d ; or area (his building's footprint, not the land) |
| street | side N/S/E/W, width when said |
| entrance | side N/S/E/W |
| setback | side front/back/sides/all or N/S/E/W, value (m) |
| rooms | role, scope, value ; or min / max |
| flats | scope floor / building / storey:<n>, value (0 = ground storey, 1 = first above it) |
| parking | scope building / flat, value or min |
| docks | value, side when said |
| room_size | role, w, d (clear inside), scope, count when «3 غرف 4×5» |
| room_area | role, value or min or max |
| height | what clear / floor, value, storey when said |
| element | role (lift, pool, garden, courtyard, stair_extra, majlis_women, maid_room, driver_room, guard_room, laundry, store, roof_terrace, balcony, mosque …), state asked / ruled_out, value when counted |
`scope` = building | floor (each storey) | flat (each flat) | storey:<n> | basement | annex. `bound` = exact (default, leave out) | min | max | about.
roles for rooms: bedroom, master_bedroom, bathroom, wc, living, majlis, majlis_men, majlis_women, dining, kitchen, office, meeting, classroom, guest_room (hotel), shop, clinic_room, store, lab, prayer, lobby,
reception, maid_room, driver_room, laundry, hall, open_office, storage_hall, cold_room, workshop, or a plain English snake_case word for anything else.
`not_requests`: numbers or things in the text that are NOT asked for (the present house, a neighbour, a price, a phone, a date, an example he dislikes, a person's age).
