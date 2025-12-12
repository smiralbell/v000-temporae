"""Rate limiting middleware for FastAPI."""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from typing import Callable, Dict, List, Tuple
from datetime import datetime, timedelta
import time


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware to rate limit requests by IP."""
    
    def __init__(
        self,
        app,
        requests_per_minute: int = 60,
        requests_per_hour: int = 1000
    ):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        self.request_times: Dict[str, List[float]] = {}
        self._last_cleanup = time.time()
        self._cleanup_interval = 300  # Clean up every 5 minutes
    
    def _get_client_ip(self, request: Request) -> str:
        """Get client IP address."""
        # Check for forwarded IP (proxy/load balancer)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        
        # Fallback to direct client IP
        if request.client:
            return request.client.host
        
        return "unknown"
    
    def _cleanup_old_requests(self):
        """Remove old request timestamps to prevent memory leak."""
        current_time = time.time()
        if current_time - self._last_cleanup < self._cleanup_interval:
            return
        
        cutoff_minute = current_time - 60
        cutoff_hour = current_time - 3600
        
        for ip, times in list(self.request_times.items()):
            # Keep only recent requests
            filtered_times = [
                t for t in times
                if t > cutoff_hour
            ]
            
            if filtered_times:
                self.request_times[ip] = filtered_times
            else:
                del self.request_times[ip]
        
        self._last_cleanup = current_time
    
    def _check_rate_limit(self, ip: str, requests_per_minute: int = None, requests_per_hour: int = None) -> Tuple[bool, str]:
        """
        Check if IP has exceeded rate limits.
        
        Args:
            ip: Client IP address
            requests_per_minute: Override per-minute limit (optional)
            requests_per_hour: Override per-hour limit (optional)
        
        Returns:
            Tuple of (allowed: bool, error_message: str)
        """
        current_time = time.time()
        
        # Use provided limits or fall back to instance defaults
        minute_limit = requests_per_minute if requests_per_minute is not None else self.requests_per_minute
        hour_limit = requests_per_hour if requests_per_hour is not None else self.requests_per_hour
        
        # Initialize if first request from this IP
        if ip not in self.request_times:
            self.request_times[ip] = []
        
        times = self.request_times[ip]
        
        # Remove timestamps older than 1 hour
        cutoff_hour = current_time - 3600
        times[:] = [t for t in times if t > cutoff_hour]
        
        # Check per-minute limit
        cutoff_minute = current_time - 60
        recent_minute = [t for t in times if t > cutoff_minute]
        
        if len(recent_minute) >= minute_limit:
            retry_after = max(1, int(60 - (current_time - recent_minute[0])))
            return False, f"Rate limit exceeded: {minute_limit} requests per minute. Retry after {retry_after} seconds."
        
        # Check per-hour limit
        if len(times) >= hour_limit:
            retry_after = max(1, int(3600 - (current_time - times[0])))
            return False, f"Rate limit exceeded: {hour_limit} requests per hour. Retry after {retry_after} seconds."
        
        # Add current request timestamp
        times.append(current_time)
        
        return True, ""
    
    async def dispatch(self, request: Request, call_next: Callable) -> JSONResponse:
        """Check rate limit before processing request."""
        # Skip rate limiting for health checks and docs
        if request.url.path in ["/", "/health", "/api/health", "/docs", "/redoc", "/openapi.json"]:
            return await call_next(request)
        
        # Endpoints that need higher rate limits (polling endpoints during sync)
        # These endpoints are read-only and used for progress tracking
        polling_endpoints = [
            "/api/connectors/",
        ]
        
        # Check if this is a polling endpoint (progress, stats, status)
        is_polling_endpoint = (
            "/progress" in request.url.path or
            "/stats" in request.url.path or
            "/status" in request.url.path
        ) and request.url.path.startswith("/api/connectors/")
        
        # Cleanup old requests periodically
        self._cleanup_old_requests()
        
        # Get client IP
        ip = self._get_client_ip(request)
        
        # For polling endpoints, use more lenient rate limiting
        if is_polling_endpoint:
            # Allow up to 30 requests per minute for polling (instead of 60 total)
            # This gives enough headroom for progress updates during sync
            allowed, error_message = self._check_rate_limit(ip, requests_per_minute=30, requests_per_hour=2000)
        else:
            # Use standard rate limits for all other endpoints
            allowed, error_message = self._check_rate_limit(ip)
        
        if not allowed:
            # Extract retry_after from error message if available
            retry_after = 60  # Default
            if "Retry after" in error_message:
                try:
                    import re
                    match = re.search(r'Retry after (\d+)', error_message)
                    if match:
                        retry_after = int(match.group(1))
                except:
                    pass
            
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Too Many Requests",
                    "message": error_message,
                    "status_code": 429,
                    "retry_after": retry_after
                },
                headers={
                    "Retry-After": str(retry_after)
                }
            )
        
        # Process request
        response = await call_next(request)
        
        # Add rate limit headers
        response.headers["X-RateLimit-Limit-Minute"] = str(self.requests_per_minute)
        response.headers["X-RateLimit-Limit-Hour"] = str(self.requests_per_hour)
        
        return response

