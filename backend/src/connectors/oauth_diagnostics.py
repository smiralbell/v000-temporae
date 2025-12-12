"""Diagnóstico completo del sistema OAuth de conectores."""
import logging
from typing import Dict, Any, Optional
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.src.database.models import Connector
from backend.src.auth.token_encryption import decrypt_token, encrypt_token

logger = logging.getLogger(__name__)


class OAuthDiagnostics:
    """Herramientas de diagnóstico para OAuth."""
    
    @staticmethod
    async def diagnose_connector_oauth(
        db: AsyncSession,
        connector_id: str,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Diagnóstico completo del estado OAuth de un conector.
        
        Returns:
            Dict con diagnóstico detallado
        """
        from uuid import UUID
        
        try:
            connector_uuid = UUID(connector_id)
            tenant_uuid = UUID(tenant_id)
        except ValueError:
            return {
                "error": "Invalid UUID format",
                "connector_id": connector_id,
                "tenant_id": tenant_id
            }
        
        result = {
            "connector_id": connector_id,
            "tenant_id": tenant_id,
            "timestamp": datetime.utcnow().isoformat(),
            "checks": {}
        }
        
        # 1. Verificar que el conector existe
        connector_result = await db.execute(
            select(Connector).where(
                Connector.id == connector_uuid,
                Connector.tenant_id == tenant_uuid
            )
        )
        connector = connector_result.scalar_one_or_none()
        
        if not connector:
            result["checks"]["connector_exists"] = {
                "status": "FAIL",
                "message": f"Connector {connector_id} not found for tenant {tenant_id}"
            }
            return result
        
        result["checks"]["connector_exists"] = {
            "status": "OK",
            "connector_type": connector.type,
            "connector_name": connector.name,
            "is_active": connector.is_active
        }
        
        # 2. Verificar oauth_token en BD
        if not connector.oauth_token:
            result["checks"]["oauth_token_present"] = {
                "status": "FAIL",
                "message": "oauth_token is None in database"
            }
            result["checks"]["access_token"] = {"status": "FAIL", "message": "No oauth_token"}
            result["checks"]["refresh_token"] = {"status": "FAIL", "message": "No oauth_token"}
            result["checks"]["expires_at"] = {"status": "FAIL", "message": "No oauth_token"}
            result["checks"]["token_type"] = {"status": "FAIL", "message": "No oauth_token"}
            return result
        
        result["checks"]["oauth_token_present"] = {
            "status": "OK",
            "oauth_token_keys": list(connector.oauth_token.keys())
        }
        
        # 3. Verificar access_token
        access_token_encrypted = connector.oauth_token.get('access_token')
        if not access_token_encrypted:
            result["checks"]["access_token"] = {
                "status": "FAIL",
                "message": "access_token missing in oauth_token"
            }
        else:
            try:
                access_token = decrypt_token(access_token_encrypted)
                result["checks"]["access_token"] = {
                    "status": "OK",
                    "encrypted_length": len(access_token_encrypted),
                    "decrypted_length": len(access_token),
                    "starts_with": access_token[:20] + "..." if len(access_token) > 20 else access_token
                }
            except Exception as e:
                result["checks"]["access_token"] = {
                    "status": "FAIL",
                    "message": f"Failed to decrypt access_token: {str(e)}"
                }
        
        # 4. Verificar refresh_token
        refresh_token_encrypted = connector.oauth_token.get('refresh_token')
        if not refresh_token_encrypted:
            result["checks"]["refresh_token"] = {
                "status": "WARNING",
                "message": "refresh_token missing (normal for Notion)"
            }
        else:
            try:
                refresh_token = decrypt_token(refresh_token_encrypted)
                result["checks"]["refresh_token"] = {
                    "status": "OK",
                    "encrypted_length": len(refresh_token_encrypted),
                    "decrypted_length": len(refresh_token)
                }
            except Exception as e:
                result["checks"]["refresh_token"] = {
                    "status": "FAIL",
                    "message": f"Failed to decrypt refresh_token: {str(e)}"
                }
        
        # 5. Verificar expires_at
        expires_at_str = connector.oauth_token.get('expires_at')
        if not expires_at_str:
            result["checks"]["expires_at"] = {
                "status": "FAIL",
                "message": "expires_at missing in oauth_token"
            }
        else:
            try:
                expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00'))
                now = datetime.utcnow()
                time_until_expiry = (expires_at.replace(tzinfo=None) - now).total_seconds()
                
                result["checks"]["expires_at"] = {
                    "status": "OK",
                    "expires_at": expires_at_str,
                    "time_until_expiry_seconds": time_until_expiry,
                    "is_expired": time_until_expiry < 0,
                    "expires_in_minutes": time_until_expiry / 60
                }
            except Exception as e:
                result["checks"]["expires_at"] = {
                    "status": "FAIL",
                    "message": f"Invalid expires_at format: {expires_at_str}, error: {str(e)}"
                }
        
        # 6. Verificar token_type
        token_type = connector.oauth_token.get('token_type')
        result["checks"]["token_type"] = {
            "status": "OK" if token_type else "WARNING",
            "token_type": token_type or "Missing (defaults to Bearer)"
        }
        
        # 7. Verificar config
        result["checks"]["config"] = {
            "status": "OK",
            "config_keys": list(connector.config.keys()) if connector.config else [],
            "has_oauth_state": bool(connector.config.get('oauth_state'))
        }
        
        # 8. Resumen
        all_checks = [check.get("status") for check in result["checks"].values()]
        critical_failures = [k for k, v in result["checks"].items() if v.get("status") == "FAIL"]
        
        # Determinar estado general
        if critical_failures:
            overall_status = "FAIL"
        elif all_checks.count("WARNING") > 0:
            overall_status = "WARNING"
        elif all_checks.count("OK") == len(all_checks):
            overall_status = "OK"
        else:
            overall_status = "UNKNOWN"
        
        result["summary"] = {
            "total_checks": len(result["checks"]),
            "ok": all_checks.count("OK"),
            "warnings": all_checks.count("WARNING"),
            "failures": all_checks.count("FAIL"),
            "critical_failures": critical_failures,
            "overall_status": overall_status
        }
        
        return result
    
    @staticmethod
    def log_diagnosis(diagnosis: Dict[str, Any]) -> None:
        """Log diagnóstico formateado."""
        logger.info("=" * 80)
        logger.info("OAUTH DIAGNOSTICS")
        logger.info("=" * 80)
        logger.info(f"Connector ID: {diagnosis.get('connector_id')}")
        logger.info(f"Tenant ID: {diagnosis.get('tenant_id')}")
        logger.info(f"Timestamp: {diagnosis.get('timestamp')}")
        logger.info("")
        
        for check_name, check_result in diagnosis.get("checks", {}).items():
            status = check_result.get("status", "UNKNOWN")
            logger.info(f"[{status}] {check_name}")
            for key, value in check_result.items():
                if key != "status":
                    logger.info(f"  {key}: {value}")
            logger.info("")
        
        summary = diagnosis.get("summary", {})
        logger.info("SUMMARY")
        logger.info(f"  Overall Status: {summary.get('overall_status')}")
        logger.info(f"  OK: {summary.get('ok')}")
        logger.info(f"  Warnings: {summary.get('warnings')}")
        logger.info(f"  Failures: {summary.get('failures')}")
        if summary.get("critical_failures"):
            logger.warning(f"  Critical Failures: {', '.join(summary['critical_failures'])}")
        logger.info("=" * 80)

