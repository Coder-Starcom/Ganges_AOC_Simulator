import random
import logging

import psycopg2
from psycopg2.pool import ThreadedConnectionPool
from psycopg2.extras import RealDictCursor

from database.config import get_database_url
from legacy.aoc.engines.pathfinder import compute_edge_weights

# --- LOGGING CONFIGURATION ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Worker %(threadName)s) %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("AOC_Engine")

DATABASE_URL = get_database_url()


def _require_database_url():
    if not DATABASE_URL:
        raise EnvironmentError(
            "CRITICAL CONFIGURATION FAULT: The 'DATABASE_URL' environment variable is unassigned."
        )

TARGET_FLIGHT_ID = 1  
TOTAL_STRESS_BOTS = 40

SIMULATION_USERS = [
    "usr_einstein_001", 
    "usr_curie_002", 
    "usr_tesla_003", 
    "usr_turing_004"
]

connection_pool = None

def init_connection_pool():
    global connection_pool
    _require_database_url()
    if connection_pool is None:
        connection_pool = ThreadedConnectionPool(
            minconn=1,
            maxconn=TOTAL_STRESS_BOTS + 5,
            dsn=DATABASE_URL,
            connect_timeout=5
        )

# --- LOCK-FREE ATOMIC TRANSACTION WORKER WITH EXPLICIT LOGGING ---
def execute_atomic_booking(worker_id, user_id, flight_id):
    if connection_pool is None:
        init_connection_pool()
    connection = None
    try:
        connection = connection_pool.getconn()
        connection.autocommit = False
        cursor = connection.cursor(cursor_factory=RealDictCursor)

        # Force statement timeout to 0 for instant atomic execution
        cursor.execute("SET statement_timeout = 0;")

        # 1. READ PHASE (Metadata retrieval)
        read_query = """
            SELECT 
                f.flight_id, f.route_id, f.aircraft_id, f.departure_timestamp, 
                f.arrival_timestamp, f.current_seat_liquidity,
                r.source_airport, r.target_airport, r.distance_km,
                a.total_seat_capacity, a.fuel_burn_liters_per_km, 
                a.hourly_crew_cost_inr, a.hourly_maint_cost_inr,
                port_src.landing_fee_inr, port_tgt.turnaround_fee_inr, 
                port_tgt.base_ground_turnaround_minutes
            FROM flight_instances f
            JOIN routes r ON f.route_id = r.route_id
            JOIN aircraft_fleet a ON f.aircraft_id = a.aircraft_id
            JOIN airports port_src ON r.source_airport = port_src.airport_code
            JOIN airports port_tgt ON r.target_airport = port_tgt.airport_code
            WHERE f.flight_id = %s;
        """
        cursor.execute(read_query, (flight_id,))
        flight_row = cursor.fetchone()

        if not flight_row:
            connection.rollback()
            cursor.close()
            connection_pool.putconn(connection)
            
            logger.warning(
                f"❌ [WORKER-{worker_id:02d}] FAILED | Target Flight ID {flight_id} does not exist in flight_instances."
            )
            return {"worker_id": worker_id, "status": "FAILED", "reason": f"Flight instance {flight_id} not found."}

        # Check pre-execution seat liquidity
        if flight_row['current_seat_liquidity'] <= 0:
            connection.rollback()
            cursor.close()
            connection_pool.putconn(connection)
            
            logger.info(
                f"🛑 [WORKER-{worker_id:02d}] DENIED | Pre-check liquidity exhausted (0 seats remaining) on Flight {flight_id}."
            )
            return {"worker_id": worker_id, "status": "DENIED", "reason": "Flight full prior to execution."}

        # 2. PRE-COMPUTE PRICING
        edge_metrics = compute_edge_weights(flight_row, fuel_multiplier=1.00)
        calculated_fare = edge_metrics["cheapest_w"]
        total_capacity = flight_row['total_seat_capacity']

        # 3. WRITE BOOKING STAGING
        insert_booking = """
            INSERT INTO bookings (user_id, simulated_fuel_price_multiplier)
            VALUES (%s, 1.00) RETURNING booking_id;
        """
        cursor.execute(insert_booking, (user_id,))
        booking_id = cursor.fetchone()['booking_id']

        # 4. ATOMIC INVENTORY DECREMENT (Last operation before commit)
        decrement_query = """
            UPDATE flight_instances 
            SET current_seat_liquidity = current_seat_liquidity - 1 
            WHERE flight_id = %s AND current_seat_liquidity > 0
            RETURNING current_seat_liquidity;
        """
        cursor.execute(decrement_query, (flight_id,))
        updated_flight = cursor.fetchone()

        if not updated_flight:
            # Overbooking caught during atomic update
            connection.rollback()
            cursor.close()
            connection_pool.putconn(connection)
            
            logger.info(
                f"🛑 [WORKER-{worker_id:02d}] DENIED | Concurrent write collision on Flight {flight_id}. Seat liquidity hit zero during update."
            )
            return {"worker_id": worker_id, "status": "DENIED", "reason": "Inventory exhausted during atomic write."}

        new_liquidity = updated_flight['current_seat_liquidity']
        seat_num = total_capacity - new_liquidity
        allocated_seat = f"{seat_num}{random.choice(['A', 'B', 'C', 'D', 'E', 'F'])}"

        # 5. WRITE TICKET LEDGER
        insert_ticket = """
            INSERT INTO tickets (booking_id, flight_id, seat_number, fare_paid_inr, class_tier)
            VALUES (%s, %s, %s, %s, 'Economy');
        """
        cursor.execute(insert_ticket, (booking_id, flight_id, allocated_seat, calculated_fare))

        connection.commit()
        cursor.close()
        connection_pool.putconn(connection)
        
        logger.info(
            f"✅ [WORKER-{worker_id:02d}] SUCCESS | Reserved Seat {allocated_seat} on Flight {flight_id} (Booking #{booking_id}) | Remaining Liquidity: {new_liquidity}"
        )
        return {
            "worker_id": worker_id, 
            "status": "SUCCESS", 
            "seat": allocated_seat, 
            "booking_id": booking_id, 
            "fare": calculated_fare
        }

    except psycopg2.Error as db_err:
        if connection:
            try:
                connection.rollback()
                cursor.close()
                connection_pool.putconn(connection)
            except Exception:
                pass
        
        logger.error(
            f"💥 [WORKER-{worker_id:02d}] DATABASE ERROR | Code: {db_err.pgcode} | Message: {db_err.pgerror.strip() if db_err.pgerror else str(db_err)}"
        )
        return {"worker_id": worker_id, "status": "ERROR", "reason": f"DB Fault ({db_err.pgcode}): {db_err}"}

    except Exception as e:
        if connection:
            try:
                connection.rollback()
                cursor.close()
                connection_pool.putconn(connection)
            except Exception:
                pass
                
        logger.error(
            f"💥 [WORKER-{worker_id:02d}] SYSTEM FAULT | Error Class: {type(e).__name__} | Exception: {str(e)}"
        )
        return {"worker_id": worker_id, "status": "ERROR", "reason": f"System Exception: {str(e)}"}