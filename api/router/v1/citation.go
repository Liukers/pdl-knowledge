package v1

import (
	"github.com/gin-gonic/gin"
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/middleware"
)

var citationApi = v1.ApiGroupApp.CitationApi

func InitCitationRouter(rg *gin.RouterGroup) {
	router := rg.Group("/citations", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	router.GET("/:id", citationApi.Get)
}
