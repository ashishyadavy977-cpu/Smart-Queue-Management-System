from hashlib import sha256
from secrets import token_urlsafe

from database import dict_cursor, transaction
from routes.token_verification import make_token_verification_reference


class DigitalPassService:
    def create_or_get(self, token_id: int, owner_user_id: int) -> dict:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT t.token_id, t.token_number, t.token_date, t.created_at, "
                    "t.status, t.appointment_id, t.user_id, s.name AS service_name "
                    "FROM tokens AS t "
                    "JOIN services AS s ON s.service_id = t.service_id "
                    "WHERE t.token_id = %s AND t.user_id = %s FOR UPDATE",
                    (token_id, owner_user_id),
                )
                token = cursor.fetchone()
                if token is None:
                    return {"error": "not_found"}

                cursor.execute(
                    "SELECT pass_id, nonce, regenerated_at "
                    "FROM qr_digital_passes WHERE token_id = %s FOR UPDATE",
                    (token_id,),
                )
                existing = cursor.fetchone()
                if existing:
                    nonce = existing["nonce"]
                else:
                    nonce = token_urlsafe(24)
                    cursor.execute(
                        "INSERT INTO qr_digital_passes "
                        "(token_id, reference_hash, nonce) "
                        "VALUES (%s, %s, %s)",
                        (
                            token_id,
                            sha256(nonce.encode("utf-8")).hexdigest(),
                            nonce,
                        ),
                    )

                reference = make_token_verification_reference(token_id, nonce)
                cursor.execute(
                    "SELECT u.full_name FROM users AS u WHERE u.user_id = %s",
                    (owner_user_id,),
                )
                user = cursor.fetchone()

                appointment = None
                if token["appointment_id"]:
                    cursor.execute(
                        "SELECT s.appointment_date, s.start_time, s.end_time "
                        "FROM appointments AS a "
                        "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                        "WHERE a.appointment_id = %s",
                        (token["appointment_id"],),
                    )
                    appointment = cursor.fetchone()

                return {
                    "token": token,
                    "customer_name": user["full_name"] if user else "",
                    "booking_type": "Appointment" if token["appointment_id"] else "Walk-in",
                    "appointment": appointment,
                    "reference": reference,
                    "reference_hash": sha256(reference.encode("utf-8")).hexdigest(),
                }

    def get_owner_pass(self, token_id: int, owner_user_id: int) -> dict | None:
        created = self.create_or_get(token_id, owner_user_id)
        return None if created.get("error") == "not_found" else created
