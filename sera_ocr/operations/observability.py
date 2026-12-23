import logging
import threading
import time
import uuid
from collections import Counter

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger=logging.getLogger("sera_ocr.access")


class Metrics:
    def __init__(self):
        self._lock=threading.Lock();self.requests=Counter();self.duration=Counter();self.in_flight=0

    def begin(self):
        with self._lock:self.in_flight+=1

    def end(self,method,status,elapsed):
        key=(method,str(status))
        with self._lock:self.in_flight-=1;self.requests[key]+=1;self.duration[key]+=elapsed

    def render(self):
        with self._lock:
            lines=["# HELP sera_http_requests_total HTTP requests.","# TYPE sera_http_requests_total counter"]
            for (method,status),value in sorted(self.requests.items()):lines.append(f'sera_http_requests_total{{method="{method}",status="{status}"}} {value}')
            lines += ["# HELP sera_http_request_duration_seconds_total Cumulative request time.","# TYPE sera_http_request_duration_seconds_total counter"]
            for (method,status),value in sorted(self.duration.items()):lines.append(f'sera_http_request_duration_seconds_total{{method="{method}",status="{status}"}} {value:.9f}')
            lines += ["# HELP sera_http_requests_in_flight Current requests.","# TYPE sera_http_requests_in_flight gauge",f"sera_http_requests_in_flight {self.in_flight}"]
        return "\n".join(lines)+"\n"


class OperationsMiddleware(BaseHTTPMiddleware):
    def __init__(self,app,metrics:Metrics):super().__init__(app);self.metrics=metrics
    async def dispatch(self,request:Request,call_next):
        supplied=request.headers.get("x-request-id","")
        request_id=supplied if 0<len(supplied)<=128 and supplied.isascii() and supplied.isprintable() else str(uuid.uuid4())
        request.state.request_id=request_id;started=time.perf_counter();self.metrics.begin()
        try:response=await call_next(request)
        except Exception:
            self.metrics.end(request.method,500,time.perf_counter()-started)
            logger.exception("request failed",extra={"request_id":request_id,"method":request.method,"path":request.url.path})
            raise
        elapsed=time.perf_counter()-started;self.metrics.end(request.method,response.status_code,elapsed)
        response.headers["X-Request-ID"]=request_id
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'"
        logger.info("request completed",extra={"request_id":request_id,"method":request.method,"path":request.url.path,"status":response.status_code,"duration_ms":round(elapsed*1000,2)})
        return response
