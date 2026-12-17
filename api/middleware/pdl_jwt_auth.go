package middleware

import (
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/internal/contract"
	"go-vue-admin/models"
	"go-vue-admin/models/constants"
	"go-vue-admin/util"
	"strings"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

func PDLJWTAuth() gin.HandlerFunc {
	return func(c *gin.Context) {
		parts := strings.SplitN(c.GetHeader("Authorization"), " ", 2)
		if len(parts) != 2 || parts[0] != "Bearer" || parts[1] == "" {
			contract.Unauthorized(c)
			c.Abort()
			return
		}
		token := parts[1]
		blacklisted, err := (&TokenBlacklist{}).IsBlacklisted(token)
		if err != nil {
			contract.Internal(c, "认证服务暂不可用")
			c.Abort()
			return
		}
		if blacklisted {
			contract.Unauthorized(c)
			c.Abort()
			return
		}
		claims, err := util.NewJWT().ParseToken(token)
		if err != nil || claims.TokenType != util.TokenTypeAccess {
			contract.Unauthorized(c)
			c.Abort()
			return
		}

		var user models.SystemUser
		if err := global.DB.Select("password_version", "status", "role_id").First(&user, claims.UserID).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				contract.Unauthorized(c)
			} else {
				contract.Internal(c, "认证服务暂不可用")
			}
			c.Abort()
			return
		}
		var role models.SystemRole
		if err := global.DB.Select("status").First(&role, user.RoleID).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				contract.Unauthorized(c)
			} else {
				contract.Internal(c, "认证服务暂不可用")
			}
			c.Abort()
			return
		}
		if user.Status != constants.UserStatusEnabled || role.Status != constants.RoleStatusEnabled || user.PasswordVersion != claims.PasswordVersion {
			contract.Unauthorized(c)
			c.Abort()
			return
		}
		c.Set("userId", claims.UserID)
		c.Set("username", claims.Username)
		c.Set("roleId", user.RoleID)
		c.Next()
	}
}
